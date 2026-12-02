#!/usr/bin/env python3
"""Benchmark the finite-observer NT spectrum against Gyoto + SIM5.

The preparation modes freeze and execute the independent external building
blocks.  ``--full-compare`` additionally consumes a source-current,
safe-precise renderer product and executes the complete scoped comparison:

* pinned Gyoto traces a finite Schwarzschild static-observer ray to the
  earliest disk/capture-certificate/escape event and evaluates ``g`` and
  ``mu_emit``;
* pinned SIM5 evaluates the one-face Page--Thorne local flux at the same
  radius, with its inner edge explicitly set to the admitted Schwarzschild
  ISCO;
* the renderer exports the production Metal ``collision64`` terminal, radius,
  redshift, emission-angle, and effective-temperature fields;
* binary64 radiometry integrates the absolute finite-observer spectrum with
  exact pixel solid angles and predeclared Gauss--Legendre bin quadrature.

``--self-test`` and ``--prepare-only`` can pass their narrow scopes, but both
always emit ``nt1PromotionPassed=false`` and
``scientificPromotionPassed=false``.  They do not consume a renderer result
and cannot be used as a signed promotion artifact.  A passing
``--full-compare`` remains a scoped Schwarzschild/static-observer result, not
whole-renderer or signed scientific promotion.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import hashlib
import json
import math
import os
import platform
import re
import secrets
import shlex
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Mapping, Sequence

try:
    import numpy as np
except (ImportError, ModuleNotFoundError):
    for candidate in (
        os.environ.get("BH_PYTHON", ""),
        str(Path.home() / "opt/anaconda3/bin/python3"),
        "/opt/homebrew/bin/python3",
        "/usr/local/bin/python3",
    ):
        if (
            not candidate
            or Path(candidate).resolve() == Path(sys.executable).resolve()
        ):
            continue
        if subprocess.run(
            [candidate, "-c", "import numpy"], capture_output=True
        ).returncode == 0:
            os.execv(candidate, [candidate, __file__, *sys.argv[1:]])
    raise


ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = (
    ROOT / "docs/realism/nt_finite_observer_gyoto_sim5_contract_v1.json"
)
CONTRACT_DOCUMENT_PATH = (
    ROOT / "docs/realism/nt_finite_observer_gyoto_sim5_v1.md"
)
CONTRACT_DETAIL_PATH = (
    ROOT / "docs/realism/nt_finite_observer_gyoto_sim5_contract_v1.md"
)
PAIR_INPUTS = ROOT / "scripts/renderer_product_pair_inputs.xcfilelist"
DEFAULT_OUT = Path("/private/tmp/bh_nt_finite_observer_gyoto_sim5")
DEFAULT_GYOTO_ROOT = Path("/private/tmp/gyoto-cedb8e5e77f2")
DEFAULT_GYOTO_BUILD = Path("/private/tmp/gyoto-build-reference")
DEFAULT_GYOTO_PREFIX = Path("/private/tmp/gyoto-install-reference")
DEFAULT_XERCES_PREFIX = Path("/private/tmp/xerces-install-gyoto")
DEFAULT_EIGEN_ROOT = Path("/private/tmp/eigen-3.4.0-gyoto")
DEFAULT_BOOST_ROOT = Path("/private/tmp/boost_1_85_0")
DEFAULT_SIM5_ROOT = Path("/private/tmp/sim5-blackhole-benchmark-clean")

GYOTO_URL = "https://github.com/gyoto/Gyoto.git"
GYOTO_COMMIT = "cedb8e5e77f2ae7e39cdec131e49ce9a71897f99"
GYOTO_ARCHIVE_SHA256 = (
    "360563a80b03f68537d581e0cdec770c1adae5075864f79dba20b60716c575b0"
)
GYOTO_SOURCE_SHA256 = {
    "include/GyotoKerrBL.h":
        "414a31b1e2924010efe2879be4dc029b4489b919c4b80c3862e7e4ca56959464",
    "include/GyotoWorldline.h":
        "8815256c4c9616958da858b54a14dc5695f182c9edb6212e807d9f66f2dea7ad",
    "lib/KerrBL.C":
        "346bad850efa3125bf5cc946fcc06bc53380743fc6655df97bc7c5e11897bc4e",
    "lib/Worldline.C":
        "a854c57162c9cbf72534d8d9601fa332e2128be6af3a39992f33705ce6e3ff5a",
}

SIM5_URL = "https://github.com/mbursa/sim5.git"
SIM5_COMMIT = "0234bfbcef1e14c1f67fc22859ab1606b1bfb1b3"
SIM5_ARCHIVE_SHA256 = (
    "ad78cc7443f164e140f7c4e37b12aadfa1baa7d76ea755928d288e5cec7669d4"
)
SIM5_SOURCE_SHA256 = {
    "src/sim5const.h":
        "f34432c8cdec2a6ad421051e9419532f452bdd724b479323d0b583b6be4c0df3",
    "src/sim5disk-nt.c":
        "b02f77fc3e977b975b3a25ae40087683394ddd8d231bd18b323948de6b09675c",
}

PLANCK = 6.62607015e-34
LIGHT = 299_792_458.0
BOLTZMANN = 1.380649e-23
GRAVITATIONAL = 6.67430e-11
SOLAR_MASS_KG = 1.98847e30
SIGMA_SB = 5.670374419e-8
KAPPA_ES_SI = 0.04
KEV_J = 1.602176634e-16
SIM5_MDOT_EDD_G_S_PER_SOLAR_MASS = 2.225475942e18
SIM5_CGS_TO_SI_FLUX = 1.0e-3

CLAIM_PROFILE = "analytic-thin-schwarzschild-static-v1"
REPORT_SCHEMA = "nt-finite-observer-gyoto-sim5-benchmark-v1"
PAIR_SCHEMA = "blackhole-renderer-product-pair-v1"
BUILD_CONTRACT_SCHEMA = "blackhole-renderer-build-contract-v3"
SOURCE_SELECTION = "renderer-product-pair-xcfilelist-v1"
# This is filled from the canonical JSON contract below and deliberately lives
# in the executable validator source.  Changing material contract semantics
# without changing/reviewing this validator must fail the self-test.
CONTRACT_CANONICAL_SHA256 = (
    "7d6ad5d847b981e9fc48ce9b5ff5173d659f39f01008343168ccb7c709eb07bd"
)
CONTRACT_SUMMARY_SHA256 = (
    "ab82ebc154923a60732bad3d1be1ce594f2a80fef14550f6a092fec455b70d4e"
)
CONTRACT_DETAIL_SHA256 = (
    "676504f9f0755469117b680bab7adfeb6b657e20a53a25624f972b7d5bfb9486"
)
COLLISION_DTYPE = np.dtype(
    [
        ("hit", "<u4"),
        ("ct", "<f4"),
        ("temperature", "<f4"),
        ("terminal_status", "<u4"),
        ("v_disk", "<f4", (4,)),
        ("direct_world", "<f4", (4,)),
        ("noise", "<f4"),
        ("emit_r_norm", "<f4"),
        ("emit_phi", "<f4"),
        ("emit_z_norm", "<f4"),
    ]
)
MASS_KG = 10.0 * SOLAR_MASS_KG
MDOT_EDD = 0.1
RADIATIVE_EFFICIENCY = 1.0 - math.sqrt(8.0 / 9.0)
# The currently admitted paper profile is the undiluted thermal NT lane.
# A color-corrected atmosphere requires its own separately admitted case.
F_COL = 1.0
R_IN_M = 6.0
R_OUT_M = 80.0
RCP_RS = 0.5 * R_OUT_M
OBSERVER_R_M = 100.0
OBSERVER_INCLINATION_RAD = 0.25 * math.pi
OBSERVER_PHI_RAD = -0.5 * math.pi
CAMERA_R_RS = 0.5 * OBSERVER_R_M
CAMERA_X_RS = 0.0
CAMERA_Y_RS = -35.35533905932738
CAMERA_Z_RS = 35.35533905932738
FOV_DEG = 90.0
MAX_STEPS = 12_000
KERR_TOL = 1.0e-5
ENERGY_EDGES_KEV = np.geomspace(0.1, 10.0, 65)
GYOTO_ESCAPE_R_M = OBSERVER_R_M + 0.01
# This is not the event horizon.  For a Schwarzschild photon arriving inward
# from r>3M, crossing this radius below the photon sphere certifies capture
# because the null effective potential decreases monotonically for r<3M.
GYOTO_CAPTURE_CERTIFICATE_R_M = 2.1
GYOTO_COPLANAR_COS_MIN = 1.0e-12
GYOTO_T_LIMIT_M = -400.0
FULL_RUNS = (
    {"id": "integrator_coarse", "width": 12, "height": 8, "h": 0.04},
    {"id": "integrator_medium", "width": 12, "height": 8, "h": 0.02},
    {"id": "integrator_fine", "width": 12, "height": 8, "h": 0.01},
    {"id": "pixel_fine", "width": 24, "height": 16, "h": 0.01},
    {"id": "pixel_convergence_coarse", "width": 48, "height": 32, "h": 0.01},
    {"id": "pixel_convergence_medium", "width": 96, "height": 64, "h": 0.01},
    {"id": "pixel_convergence_fine", "width": 192, "height": 128, "h": 0.01},
)
HIGH_RESOLUTION_VALIDITY_GUARD = {
    "id": "pixel_validity_guard_384x256",
    "width": 384,
    "height": 256,
    "h": 0.01,
}
CAPTURE_PROBE = {
    "id": "terminal_capture_probe",
    "width": 1,
    "height": 1,
    "h": 0.01,
    "expectedTerminal": 2,
}
INTEGRATOR_LADDER = (
    "integrator_coarse",
    "integrator_medium",
    "integrator_fine",
)
PIXEL_LADDER = (
    "pixel_convergence_coarse",
    "pixel_convergence_medium",
    "pixel_convergence_fine",
)
EXPECTED_HARD_THRESHOLDS = {
    "terminalMismatchCount": 0,
    "hitMaskMismatchCount": 0,
    "hitRadiusMaxAbsM": 0.003,
    "gFactorMaxRelative": 0.0005,
    "muEmitMaxAbs": 0.0005,
    "significantBinFloorOfPeak": 1.0e-8,
    "fineSpectrumMaxRelative": 0.005,
    "fineIntegratedPhotonFluxRelative": 0.002,
    "fineIntegratedEnergyFluxRelative": 0.002,
    "productionIntegratorFineChangeRelative": 0.001,
    "externalIntegratorFineChangeRelative": 0.001,
    "productionPixelFineChangeRelative": 0.002,
    "externalPixelFineChangeRelative": 0.002,
    "spectralOrder4To8Relative": 1.0e-7,
}


class PreparationError(RuntimeError):
    """A frozen external identity, compile, or smoke contract failed."""


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    return sha256_bytes(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True
        ).encode("ascii")
    )


def stable_source_snapshot(path: Path) -> dict[str, Any]:
    before = os.lstat(path)
    if (
        stat.S_ISLNK(before.st_mode)
        or not stat.S_ISREG(before.st_mode)
        or before.st_nlink != 1
    ):
        raise PreparationError(
            f"validator input must be a single-link regular file: {path}"
        )
    payload = path.read_bytes()
    after = os.lstat(path)
    identity_fields = (
        "st_dev", "st_ino", "st_mode", "st_uid", "st_nlink", "st_size",
        "st_mtime_ns", "st_ctime_ns",
    )
    if any(getattr(before, key) != getattr(after, key) for key in identity_fields):
        raise PreparationError(f"validator input changed while reading: {path}")
    if len(payload) != before.st_size:
        raise PreparationError(f"validator input size changed while reading: {path}")
    return {
        "path": str(path),
        "bytes": payload,
        "sha256": sha256_bytes(payload),
        "device": before.st_dev,
        "inode": before.st_ino,
        "mode": stat.S_IMODE(before.st_mode),
        "uid": before.st_uid,
        "nlink": before.st_nlink,
        "size": before.st_size,
        "mtimeNS": before.st_mtime_ns,
        "ctimeNS": before.st_ctime_ns,
    }


def source_snapshot_stable(snapshot: Mapping[str, Any]) -> tuple[bool, dict[str, Any]]:
    path = Path(str(snapshot["path"]))
    try:
        current = stable_source_snapshot(path)
    except Exception as error:
        return False, {
            "path": str(path),
            "stable": False,
            "failure": f"{type(error).__name__}: {error}",
        }
    compared = (
        "sha256", "device", "inode", "mode", "uid", "nlink", "size",
        "mtimeNS",
    )
    stable = all(current[key] == snapshot[key] for key in compared)
    return stable, {
        key: value for key, value in current.items() if key != "bytes"
    } | {"stable": stable}


def _absolute_without_resolving(path: Path) -> Path:
    return Path(os.path.abspath(os.fspath(path.expanduser())))


def _reject_symlink_components(path: Path) -> None:
    absolute = _absolute_without_resolving(path)
    current = Path(absolute.anchor)
    for component in absolute.parts[1:]:
        current /= component
        try:
            info = os.lstat(current)
        except FileNotFoundError:
            return
        if stat.S_ISLNK(info.st_mode):
            raise PreparationError(
                f"scientific output path contains a symlink component: {current}"
            )


def _validate_private_directory(path: Path) -> os.stat_result:
    info = os.lstat(path)
    if (
        stat.S_ISLNK(info.st_mode)
        or not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) != 0o700
    ):
        raise PreparationError(
            "scientific output directory must be a current-user-owned "
            f"non-symlink directory with mode 0700: {path}"
        )
    return info


def create_fresh_private_output_directory(requested: Path) -> Path:
    path = _absolute_without_resolving(requested)
    _reject_symlink_components(path.parent)
    if os.path.lexists(path):
        raise PreparationError(
            "scientific benchmark output root already exists; choose a fresh "
            f"path so prior evidence cannot be reused: {path}"
        )
    if not path.parent.is_dir():
        raise PreparationError(
            f"scientific benchmark output parent does not exist: {path.parent}"
        )
    os.mkdir(path, 0o700)
    _validate_private_directory(path)
    return path


def create_private_subdirectory(parent: Path, leaf: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", leaf):
        raise PreparationError(f"unsafe scientific output directory leaf: {leaf!r}")
    parent_info = _validate_private_directory(parent)
    child = parent / leaf
    os.mkdir(child, 0o700)
    child_info = _validate_private_directory(child)
    parent_after = _validate_private_directory(parent)
    if (
        parent_info.st_dev,
        parent_info.st_ino,
    ) != (
        parent_after.st_dev,
        parent_after.st_ino,
    ):
        raise PreparationError(f"scientific output parent changed: {parent}")
    if child_info.st_dev != parent_info.st_dev:
        raise PreparationError(
            f"scientific output subdirectory crossed devices: {child}"
        )
    return child


def atomic_json(path: Path, value: Any) -> dict[str, Any]:
    parent_info = _validate_private_directory(path.parent)
    if os.path.lexists(path):
        raise PreparationError(f"refusing to replace scientific report: {path}")
    payload = (
        json.dumps(value, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    partial = path.with_name(
        f".{path.name}.partial-{secrets.token_hex(16)}"
    )
    directory_flags = os.O_RDONLY
    if hasattr(os, "O_DIRECTORY"):
        directory_flags |= os.O_DIRECTORY
    if hasattr(os, "O_NOFOLLOW"):
        directory_flags |= os.O_NOFOLLOW
    directory_fd = os.open(path.parent, directory_flags)
    held_parent = os.fstat(directory_fd)
    if (
        held_parent.st_dev,
        held_parent.st_ino,
    ) != (
        parent_info.st_dev,
        parent_info.st_ino,
    ):
        os.close(directory_fd)
        raise PreparationError("scientific report parent changed before write")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = -1
    created_identity: tuple[int, int] | None = None
    try:
        descriptor = os.open(
            partial.name, flags, 0o600, dir_fd=directory_fd
        )
        created = os.fstat(descriptor)
        created_identity = (created.st_dev, created.st_ino)
        stream = os.fdopen(descriptor, "wb", closefd=True)
        descriptor = -1
        with stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(
            partial.name,
            path.name,
            src_dir_fd=directory_fd,
            dst_dir_fd=directory_fd,
            follow_symlinks=False,
        )
        os.unlink(partial.name, dir_fd=directory_fd)
        os.fsync(directory_fd)
        verify_flags = os.O_RDONLY
        if hasattr(os, "O_NOFOLLOW"):
            verify_flags |= os.O_NOFOLLOW
        verify_fd = os.open(path.name, verify_flags, dir_fd=directory_fd)
        try:
            before = os.fstat(verify_fd)
            digest = hashlib.sha256()
            while True:
                block = os.read(verify_fd, 1 << 20)
                if not block:
                    break
                digest.update(block)
            after = os.fstat(verify_fd)
        finally:
            os.close(verify_fd)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.getuid()
            or before.st_nlink != 1
            or stat.S_IMODE(before.st_mode) != 0o600
            or before.st_size != len(payload)
            or (before.st_dev, before.st_ino) != created_identity
            or digest.hexdigest() != sha256_bytes(payload)
            or (
                before.st_dev,
                before.st_ino,
                before.st_mode,
                before.st_uid,
                before.st_nlink,
                before.st_size,
                before.st_mtime_ns,
                before.st_ctime_ns,
            )
            != (
                after.st_dev,
                after.st_ino,
                after.st_mode,
                after.st_uid,
                after.st_nlink,
                after.st_size,
                after.st_mtime_ns,
                after.st_ctime_ns,
            )
        ):
            raise PreparationError(
                f"scientific report failed final file checks: {path}"
            )
        # Re-bind the held directory and report inode to the nominal path at
        # the publication boundary. All writes above remain dirfd-relative;
        # this second descriptor exists only to prove the user-facing
        # namespace still names those same objects.
        nominal_parent_fd = os.open(path.parent, directory_flags)
        try:
            nominal_parent = os.fstat(nominal_parent_fd)
            if (
                nominal_parent.st_dev,
                nominal_parent.st_ino,
            ) != (
                held_parent.st_dev,
                held_parent.st_ino,
            ):
                raise PreparationError(
                    "scientific report parent namespace changed before return"
                )
            nominal_fd = os.open(
                path.name, verify_flags, dir_fd=nominal_parent_fd
            )
            try:
                nominal_before = os.fstat(nominal_fd)
                nominal_digest = hashlib.sha256()
                while True:
                    block = os.read(nominal_fd, 1 << 20)
                    if not block:
                        break
                    nominal_digest.update(block)
                nominal_after = os.fstat(nominal_fd)
            finally:
                os.close(nominal_fd)
            if (
                (nominal_before.st_dev, nominal_before.st_ino)
                != created_identity
                or nominal_digest.hexdigest() != digest.hexdigest()
                or (
                    nominal_before.st_dev,
                    nominal_before.st_ino,
                    nominal_before.st_mode,
                    nominal_before.st_uid,
                    nominal_before.st_nlink,
                    nominal_before.st_size,
                    nominal_before.st_mtime_ns,
                    nominal_before.st_ctime_ns,
                )
                != (
                    nominal_after.st_dev,
                    nominal_after.st_ino,
                    nominal_after.st_mode,
                    nominal_after.st_uid,
                    nominal_after.st_nlink,
                    nominal_after.st_size,
                    nominal_after.st_mtime_ns,
                    nominal_after.st_ctime_ns,
                )
            ):
                raise PreparationError(
                    "scientific report nominal path does not name the "
                    "published bytes"
                )
        finally:
            os.close(nominal_parent_fd)
        return {
            "path": str(path),
            "sha256": digest.hexdigest(),
            "bytes": before.st_size,
            "device": before.st_dev,
            "inode": before.st_ino,
            "mode": stat.S_IMODE(before.st_mode),
            "nlink": before.st_nlink,
            "reportHeldInodeAndDigestVerifiedAtPublication": True,
            "nominalNamespaceMatchedDuringRebindCheck": True,
            "nominalPathPersistenceGuaranteed": False,
        }
    except Exception:
        if descriptor >= 0:
            os.close(descriptor)
        for leaf in (path.name, partial.name):
            try:
                current = os.stat(
                    leaf, dir_fd=directory_fd, follow_symlinks=False
                )
            except FileNotFoundError:
                continue
            if created_identity is not None and (
                current.st_dev,
                current.st_ino,
            ) == created_identity:
                os.unlink(leaf, dir_fd=directory_fd)
        os.fsync(directory_fd)
        raise
    finally:
        os.close(directory_fd)


def run(
    command: Sequence[str | Path],
    *,
    cwd: Path = ROOT,
    input_text: str | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        [str(item) for item in command],
        cwd=str(cwd),
        input=input_text,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if check and result.returncode != 0:
        raise PreparationError(
            f"command failed ({result.returncode}): "
            f"{shlex.join([str(item) for item in command])}\n"
            f"stdout:\n{result.stdout[-6000:]}\n"
            f"stderr:\n{result.stderr[-6000:]}"
        )
    return result


def git_object(root: Path, commit: str, relative: str) -> bytes:
    result = subprocess.run(
        ["git", "show", f"{commit}:{relative}"],
        cwd=str(root),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode != 0:
        raise PreparationError(
            f"cannot read pinned git object {commit}:{relative}: "
            f"{result.stderr.decode('utf-8', errors='replace')[-2000:]}"
        )
    return result.stdout


def git_archive_sha256(root: Path, commit: str) -> str:
    result = subprocess.run(
        ["git", "archive", "--format=tar", commit],
        cwd=str(root),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode != 0:
        raise PreparationError(
            f"cannot archive pinned checkout {root}: "
            f"{result.stderr.decode('utf-8', errors='replace')[-2000:]}"
        )
    return sha256_bytes(result.stdout)


def verify_git_checkout(
    *,
    root: Path,
    url: str,
    commit: str,
    archive_sha256: str,
    source_sha256: dict[str, str],
    name: str,
) -> dict[str, Any]:
    if not (root / ".git").is_dir():
        raise PreparationError(f"{name} is not a git checkout: {root}")
    head = run(["git", "rev-parse", "HEAD"], cwd=root).stdout.strip()
    if head != commit:
        raise PreparationError(
            f"{name} checkout is {head}, expected pinned {commit}; "
            "the validator will not mutate it"
        )
    remote = run(["git", "remote", "get-url", "origin"], cwd=root).stdout.strip()
    if remote.rstrip("/") not in {
        url.rstrip("/"),
        url.removesuffix(".git").rstrip("/"),
    }:
        raise PreparationError(
            f"{name} origin {remote!r} is not the pinned official source {url!r}"
        )
    tracked = run(
        ["git", "status", "--porcelain", "--untracked-files=no"], cwd=root
    ).stdout.strip()
    if tracked:
        raise PreparationError(f"{name} tracked worktree is not pristine:\n{tracked}")

    object_rows: dict[str, Any] = {}
    for relative, expected in source_sha256.items():
        payload = git_object(root, commit, relative)
        actual = sha256_bytes(payload)
        if actual != expected:
            raise PreparationError(
                f"{name} pinned object hash changed for {relative}: "
                f"{actual} != {expected}"
            )
        blob = run(
            ["git", "rev-parse", f"{commit}:{relative}"], cwd=root
        ).stdout.strip()
        object_rows[relative] = {
            "gitBlob": blob,
            "bytes": len(payload),
            "sha256": actual,
        }
    archive = git_archive_sha256(root, commit)
    if archive != archive_sha256:
        raise PreparationError(
            f"{name} git archive hash {archive} != {archive_sha256}"
        )
    return {
        "officialSourceURL": url,
        "checkout": str(root),
        "origin": remote,
        "revision": head,
        "trackedWorktreePristine": True,
        "gitArchiveTarSHA256": archive,
        "sourceObjects": object_rows,
    }


def extract_braced_function(
    source: str, name: str, *, return_pattern: str = r"(?:DEVICEFUNC\s+)?double"
) -> str:
    match = re.search(rf"\b{return_pattern}\s+{re.escape(name)}\s*\(", source)
    if match is None:
        raise PreparationError(f"pinned function {name} not found")
    brace = source.find("{", match.end())
    if brace < 0:
        raise PreparationError(f"pinned function {name} has no opening brace")
    depth = 0
    for index in range(brace, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[match.start() : index + 1]
    raise PreparationError(f"pinned function {name} has no closing brace")


GYOTO_HARNESS_SOURCE = r'''
#include <GyotoKerrBL.h>
#include <GyotoPhoton.h>
#include <GyotoSmartPointer.h>
#include <GyotoUtils.h>
#include <GyotoWorldline.h>

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <iomanip>
#include <iostream>
#include <limits>
#include <string>

namespace {

bool finite4(double const value[4]) {
  for (int i = 0; i < 4; ++i)
    if (!std::isfinite(value[i])) return false;
  return true;
}

void constants(Gyoto::Metric::KerrBL const& metric,
               Gyoto::state_t const& state,
               double& energy, double& angular_momentum,
               double& null_value) {
  double position[4] = {state[0], state[1], state[2], state[3]};
  double tangent[4] = {state[4], state[5], state[6], state[7]};
  double g[4][4];
  metric.gmunu(g, position);
  double covariant[4] = {0.0, 0.0, 0.0, 0.0};
  for (int mu = 0; mu < 4; ++mu)
    for (int nu = 0; nu < 4; ++nu)
      covariant[mu] += g[mu][nu] * tangent[nu];
  energy = -covariant[0];
  angular_momentum = covariant[3];
  null_value = metric.ScalarProd(position, tangent, tangent);
}

bool bracketed(double left, double right) {
  return std::isfinite(left) && std::isfinite(right) &&
         (std::abs(left) <= 2.0e-13 || std::abs(right) <= 2.0e-13 ||
          std::signbit(left) != std::signbit(right));
}

Gyoto::state_t root_coordinate(
    Gyoto::Photon& line, Gyoto::state_t left, Gyoto::state_t right,
    int coordinate, double target) {
  double time_left = left[0], time_right = right[0];
  double f_left = left[coordinate] - target;
  double f_right = right[coordinate] - target;
  if (time_left < time_right) {
    std::swap(time_left, time_right);
    std::swap(f_left, f_right);
  }
  Gyoto::state_t root(8);
  if (std::abs(f_left) <= 2.0e-13) return left;
  if (std::abs(f_right) <= 2.0e-13) return right;
  for (int iteration = 0; iteration < 80; ++iteration) {
    double const midpoint = 0.5 * (time_left + time_right);
    line.getCoord(midpoint, root, false);
    double const f_mid = root[coordinate] - target;
    if (std::abs(f_mid) <= 2.0e-14 ||
        std::abs(time_left - time_right) <=
            2.0e-13 * std::max(1.0, std::abs(midpoint))) {
      time_left = midpoint;
      time_right = midpoint;
      break;
    }
    if (std::signbit(f_left) != std::signbit(f_mid)) {
      time_right = midpoint;
      f_right = f_mid;
    } else {
      time_left = midpoint;
      f_left = f_mid;
    }
  }
  line.getCoord(0.5 * (time_left + time_right), root, false);
  return root;
}

}  // namespace

int main() {
  Gyoto::verbose(GYOTO_QUIET_VERBOSITY);
  std::ios::sync_with_stdio(false);
  std::cin.tie(nullptr);
  std::cout << std::scientific << std::setprecision(17);

  std::string run_id;
  double r_obs, theta_obs, phi_obs, roll, r_inner, r_outer;
  double r_escape, r_capture_certificate, t_limit, step, n1, n2, n3;
  while (std::cin >> run_id >> r_obs >> theta_obs >> phi_obs >> roll
                  >> r_inner >> r_outer >> r_escape >> r_capture_certificate
                  >> t_limit >> step >> n1 >> n2 >> n3) {
    int status = 4;
    std::size_t stored = 0, crossings = 0;
    double hit_t = 0.0, hit_r = 0.0, hit_theta = 0.0, hit_phi = 0.0;
    double g_factor = 0.0, mu_emit = 0.0;
    double initial_null = 0.0, hit_null = 0.0;
    double initial_energy = 0.0, hit_energy = 0.0;
    double initial_lz = 0.0, hit_lz = 0.0;
    try {
      bool valid = std::isfinite(r_obs) && r_obs > 2.0 &&
                   std::isfinite(theta_obs) && theta_obs > 0.0 &&
                   theta_obs < M_PI &&
                   std::abs(std::cos(theta_obs)) >= 1.0e-12 &&
                   std::isfinite(phi_obs) &&
                   std::isfinite(roll) && r_inner >= 6.0 &&
                   r_outer > r_inner && r_escape > r_obs &&
                   r_capture_certificate > 2.0 &&
                   r_capture_certificate < 3.0 &&
                   t_limit < 0.0 && step > 0.0 &&
                   std::isfinite(n1) && std::isfinite(n2) &&
                   std::isfinite(n3);
      double const n_norm = n1*n1 + n2*n2 + n3*n3;
      valid = valid && std::abs(n_norm - 1.0) <= 2.0e-12;
      if (!valid) {
        std::cout << run_id << " 4 0 0"
                  << " 0 0 0 0 0 0 0 0 0 0 0 0\n";
        continue;
      }

      Gyoto::SmartPointer<Gyoto::Metric::KerrBL> metric(
          new Gyoto::Metric::KerrBL());
      metric->spin(0.0);
      double event[4] = {0.0, r_obs, theta_obs, phi_obs};
      double observer[4] = {0.0, 0.0, 0.0, 0.0};
      double metric_cov[4][4];
      metric->gmunu(metric_cov, event);
      observer[0] = 1.0 / std::sqrt(-metric_cov[0][0]);

      double screen1[4], screen2[4], screen3[4];
      metric->observerTetrad(event, observer, screen1, screen2, screen3);
      // Pinned Gyoto returns (-e_phi,-e_theta,-e_r).  The renderer's
      // non-axis camera uses (right,up,back)=(+e_phi,-e_theta,+e_r).
      double right0[4], up0[4], back[4], right[4], up[4];
      for (int mu = 0; mu < 4; ++mu) {
        right0[mu] = -screen1[mu];
        up0[mu] = screen2[mu];
        back[mu] = -screen3[mu];
        right[mu] = std::cos(roll)*right0[mu] + std::sin(roll)*up0[mu];
        up[mu] = -std::sin(roll)*right0[mu] + std::cos(roll)*up0[mu];
      }
      double k[4];
      for (int mu = 0; mu < 4; ++mu)
        k[mu] = observer[mu] - n1*right[mu] - n2*up[mu] - n3*back[mu];
      initial_null = metric->ScalarProd(event, k, k);
      double const initial_frequency =
          -metric->ScalarProd(event, k, observer);

      double initial[8];
      for (int mu = 0; mu < 4; ++mu) {
        initial[mu] = event[mu];
        initial[mu+4] = k[mu];
      }
      Gyoto::Photon line;
      line.integrator("runge_kutta_fehlberg78");
      line.integ31(false);
      line.adaptive(false);
      line.delta(step);
      line.maxiter(2000000);
      line.normTol(1.0e-12);
      line.setInitialCondition(metric, initial, -1);
      line.xFill(t_limit, false);

      std::size_t const i0 = line.getI0();
      std::size_t const imin = line.getImin();
      stored = i0 >= imin ? i0 - imin + 1 : 0;
      if (stored < 2) {
        status = 5;
      } else {
        Gyoto::state_t initial_state(8);
        line.getCoord(i0, initial_state);
        constants(*metric, initial_state, initial_energy, initial_lz,
                  initial_null);
        status = 5;
        for (std::size_t index = i0; index > imin; --index) {
          Gyoto::state_t left(8), right_state(8);
          line.getCoord(index, left);
          line.getCoord(index-1, right_state);
          int segment_status = 0;
          Gyoto::state_t event_state(8);
          double event_time = -std::numeric_limits<double>::infinity();

          double const f_left = left[2] - 0.5*M_PI;
          double const f_right = right_state[2] - 0.5*M_PI;
          if (bracketed(f_left, f_right)) {
            ++crossings;
            Gyoto::state_t disk =
                root_coordinate(line, left, right_state, 2, 0.5*M_PI);
            if (std::isfinite(disk[1]) &&
                disk[1] > r_inner && disk[1] < r_outer) {
              segment_status = 1;
              event_state = disk;
              event_time = disk[0];
            }
          }

          double const h_left = left[1] - r_capture_certificate;
          double const h_right = right_state[1] - r_capture_certificate;
          if (bracketed(h_left, h_right) && right_state[1] < left[1]) {
            Gyoto::state_t capture =
                root_coordinate(
                    line, left, right_state, 1, r_capture_certificate);
            if (capture[0] > event_time) {
              segment_status = 2;
              event_state = capture;
              event_time = capture[0];
            }
          }

          double const e_left = left[1] - r_escape;
          double const e_right = right_state[1] - r_escape;
          if (bracketed(e_left, e_right) && right_state[1] > left[1]) {
            Gyoto::state_t escape =
                root_coordinate(line, left, right_state, 1, r_escape);
            if (escape[0] > event_time) {
              segment_status = 3;
              event_state = escape;
              event_time = escape[0];
            }
          }
          if (segment_status == 0) continue;
          status = segment_status;
          hit_t = event_state[0];
          hit_r = event_state[1];
          hit_theta = event_state[2];
          hit_phi = event_state[3];
          constants(*metric, event_state, hit_energy, hit_lz, hit_null);
          if (status == 1) {
            double position[4] = {
                event_state[0], event_state[1],
                event_state[2], event_state[3]};
            double tangent[4] = {
                event_state[4], event_state[5],
                event_state[6], event_state[7]};
            double emitter[4] = {0.0, 0.0, 0.0, 0.0};
            // The renderer's Schwarzschild thin lane has negative coordinate
            // phi for orbital scale +1 under its stored e_phi convention.
            metric->circularVelocity(position, emitter, -1.0);
            double normal[4] = {0.0, 0.0, 1.0/event_state[1], 0.0};
            double const nu_emit =
                -metric->ScalarProd(position, tangent, emitter);
            double const normal_frequency =
                metric->ScalarProd(position, tangent, normal);
            if (!(initial_frequency > 0.0 && nu_emit > 0.0)) {
              status = 4;
            } else {
              g_factor = initial_frequency / nu_emit;
              mu_emit = std::abs(normal_frequency) / nu_emit;
              if (!(std::isfinite(g_factor) && g_factor > 0.0 &&
                    std::isfinite(mu_emit) && mu_emit >= 0.0 &&
                    mu_emit <= 1.0 + 2.0e-12))
                status = 4;
            }
          }
          break;
        }
        if (status == 5) {
          // Preserve the terminal stored state for fail-closed diagnostics.
          // This never reclassifies an unresolved ray.
          Gyoto::state_t final_state(8);
          line.getCoord(imin, final_state);
          hit_t = final_state[0];
          hit_r = final_state[1];
          hit_theta = final_state[2];
          hit_phi = final_state[3];
          constants(*metric, final_state, hit_energy, hit_lz, hit_null);
        }
      }
    } catch (...) {
      status = 4;
    }
    std::cout << run_id << ' ' << status << ' ' << stored << ' '
              << crossings << ' ' << hit_t << ' ' << hit_r << ' '
              << hit_theta << ' ' << hit_phi << ' ' << g_factor << ' '
              << mu_emit << ' ' << initial_null << ' ' << hit_null << ' '
              << initial_energy << ' ' << hit_energy << ' '
              << initial_lz << ' ' << hit_lz << '\n';
  }
  return 0;
}
'''


def find_gyoto_core(build: Path, prefix: Path) -> Path:
    candidates = [
        path
        for path in sorted((prefix / "lib").glob("libgyoto-*.dylib"))
        if "stdplug" not in path.name and not path.is_symlink()
    ]
    if not candidates:
        candidates = [
            path
            for path in sorted((build / "lib/.libs").glob("libgyoto-*.dylib"))
            if "stdplug" not in path.name and not path.is_symlink()
        ]
    if not candidates:
        raise PreparationError("pinned Gyoto core library is unavailable")
    return candidates[0]


def compile_gyoto_harness(
    args: argparse.Namespace, out_dir: Path
) -> tuple[Path, list[str], dict[str, Any]]:
    source_path = out_dir / "gyoto_nt_finite_observer_harness.cpp"
    source_path.write_text(GYOTO_HARNESS_SOURCE, encoding="utf-8")
    binary = out_dir / "gyoto_nt_finite_observer_harness"
    core = find_gyoto_core(args.gyoto_build, args.gyoto_prefix)
    kerr_object = (
        args.gyoto_build / "lib/.libs/libgyoto_stdplug_la-KerrBL.o"
    )
    required = [
        kerr_object,
        args.gyoto_root / "include/GyotoKerrBL.h",
        args.gyoto_build / "include/GyotoConfig.h",
        args.eigen_root / "Eigen/Dense",
        args.boost_root / "boost/array.hpp",
        args.xerces_prefix / "include/xercesc/util/PlatformUtils.hpp",
    ]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise PreparationError(f"Gyoto harness dependencies missing: {missing}")
    command = [
        args.clangxx,
        "-std=c++17",
        "-O2",
        "-DGYOTO_NO_DEPRECATED",
        "-D_THREAD_SAFE",
        "-pthread",
        f"-I{args.gyoto_root / 'include'}",
        f"-I{args.gyoto_build / 'include'}",
        f"-I{args.eigen_root}",
        f"-I{args.boost_root}",
        f"-I{args.xerces_prefix / 'include'}",
        str(source_path),
        str(kerr_object),
        str(core),
        f"-L{args.xerces_prefix / 'lib'}",
        "-lxerces-c",
        f"-Wl,-rpath,{args.gyoto_prefix / 'lib'}",
        f"-Wl,-rpath,{args.xerces_prefix / 'lib'}",
        "-ldl",
        "-o",
        str(binary),
    ]
    run(command)
    return binary, command, {
        "source": str(source_path),
        "sourceSHA256": sha256_file(source_path),
        "binary": str(binary),
        "binarySHA256": sha256_file(binary),
        "coreLibrary": str(core),
        "coreLibrarySHA256": sha256_file(core),
        "kerrObject": str(kerr_object),
        "kerrObjectSHA256": sha256_file(kerr_object),
    }


def build_sim5_harness(
    sim5_root: Path, out_dir: Path, compiler: str
) -> tuple[Path, list[str], dict[str, Any]]:
    source_bytes = git_object(sim5_root, SIM5_COMMIT, "src/sim5disk-nt.c")
    source = source_bytes.decode("utf-8")
    declarations_match = re.search(
        r"static float disk_nt_bh_mass[\s\S]*?"
        r"static int\s+disk_nt_options\s*=\s*0\s*;",
        source,
    )
    if declarations_match is None:
        raise PreparationError("SIM5 NT static declarations not found")
    declarations = declarations_match.group(0)
    flux = extract_braced_function(source, "disk_nt_flux")
    extracted = declarations + "\n" + flux
    harness = f"""
#include <math.h>
#include <stdio.h>
#define DEVICEFUNC
#define sqr(x) ((x) * (x))

{extracted}

int main(void) {{
  double mass_solar, mdot_edd, spin, inner_radius, radius;
  while (scanf("%lf %lf %lf %lf %lf",
               &mass_solar, &mdot_edd, &spin,
               &inner_radius, &radius) == 5) {{
    disk_nt_bh_mass = (float)mass_solar;
    disk_nt_disk_mdot = (float)mdot_edd;
    disk_nt_bh_spin = (float)spin;
    disk_nt_disk_rms = (float)inner_radius;
    double const flux_cgs = disk_nt_flux(radius);
    printf("%.17g %.17g %.17g %.17g %.17g %.17g\\n",
           (double)disk_nt_bh_mass, (double)disk_nt_disk_mdot,
           (double)disk_nt_bh_spin, (double)disk_nt_disk_rms,
           radius, flux_cgs);
  }}
  return 0;
}}
"""
    source_path = out_dir / "sim5_nt_exact_inner_flux_harness.c"
    binary = out_dir / "sim5_nt_exact_inner_flux_harness"
    source_path.write_text(harness, encoding="utf-8")
    command = [
        compiler,
        "-O2",
        "-std=gnu11",
        str(source_path),
        "-lm",
        "-o",
        str(binary),
    ]
    run(command)
    return binary, command, {
        "source": str(source_path),
        "sourceSHA256": sha256_file(source_path),
        "compiledPinnedExtractSHA256": sha256_bytes(
            extracted.encode("utf-8")
        ),
        "binary": str(binary),
        "binarySHA256": sha256_file(binary),
        "compiledFunctions": ["disk_nt_flux"],
        "innerRadiusPolicy": "explicit exact admitted inner radius; no SIM5 +1e-3M setup offset",
    }


def parse_gyoto_rows(text: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for line_number, line in enumerate(text.splitlines(), 1):
        tokens = line.split()
        if not tokens:
            continue
        if len(tokens) != 16:
            raise PreparationError(
                f"Gyoto harness line {line_number}: expected 16 tokens, "
                f"got {len(tokens)}"
            )
        if (
            re.fullmatch(r"[A-Za-z0-9_.-]+", tokens[0]) is None
            or tokens[0] in seen_ids
        ):
            raise PreparationError(
                f"Gyoto harness line {line_number}: unsafe or duplicate id"
            )
        values = [float(token) for token in tokens[1:]]
        if any(not math.isfinite(value) for value in values):
            raise PreparationError(
                f"Gyoto harness line {line_number}: nonfinite value"
            )
        integer_values = values[:3]
        if any(value != math.trunc(value) for value in integer_values):
            raise PreparationError(
                f"Gyoto harness line {line_number}: fractional integer field"
            )
        status, stored, crossings = (int(value) for value in integer_values)
        if status not in {1, 2, 3, 4, 5} or stored < 0 or crossings < 0:
            raise PreparationError(
                f"Gyoto harness line {line_number}: integer field out of range"
            )
        seen_ids.add(tokens[0])
        rows.append(
            {
                "id": tokens[0],
                "status": status,
                "storedStates": stored,
                "equatorialCrossings": crossings,
                "eventTimeM": values[3],
                "eventRadiusM": values[4],
                "eventThetaRad": values[5],
                "eventPhiRad": values[6],
                "gFactor": values[7],
                "muEmit": values[8],
                "initialNull": values[9],
                "eventNull": values[10],
                "initialEnergy": values[11],
                "eventEnergy": values[12],
                "initialAngularMomentum": values[13],
                "eventAngularMomentum": values[14],
            }
        )
    return rows


def parse_sim5_rows(text: str) -> list[dict[str, float]]:
    rows: list[dict[str, float]] = []
    for line_number, line in enumerate(text.splitlines(), 1):
        tokens = line.split()
        if not tokens:
            continue
        if len(tokens) != 6:
            raise PreparationError(
                f"SIM5 harness line {line_number}: expected 6 values"
            )
        values = [float(token) for token in tokens]
        rows.append(
            {
                "storedMassSolar": values[0],
                "storedMdotEdd": values[1],
                "storedSpin": values[2],
                "storedInnerRadiusM": values[3],
                "radiusM": values[4],
                "fluxErgCmMinus2SMinus1": values[5],
            }
        )
    return rows


def relative_drift(left: float, right: float) -> float:
    return abs(left - right) / max(abs(left), abs(right), 1.0e-300)


def normalize3(values: Sequence[float]) -> tuple[float, float, float]:
    norm = math.sqrt(math.fsum(value * value for value in values))
    if not norm > 0.0:
        raise ValueError("cannot normalize a zero vector")
    return tuple(value / norm for value in values)  # type: ignore[return-value]


def gyoto_smoke(binary: Path, out_dir: Path) -> dict[str, Any]:
    # Keep a nonzero screen-right component so Lz is nonzero and the smoke is
    # sensitive to the renderer's signed circular-orbit convention.  The
    # smaller screen-up component still directs the ray through the annulus.
    n = normalize3((0.05, -0.0760, -0.9958))
    lines = []
    for index, step in enumerate((0.04, 0.02, 0.01)):
        lines.append(
            " ".join(
                [
                    f"smoke_L{index}",
                    "100", f"{0.25 * math.pi:.17g}", "0", "0",
                    "6", "80", "300", f"{2.0 * (1.0 + 1.0e-5):.17g}",
                    "-1000", f"{step:.17g}",
                    *(f"{value:.17g}" for value in n),
                ]
            )
        )
    input_text = "\n".join(lines) + "\n"
    completed = run([binary], input_text=input_text)
    stdout_path = out_dir / "gyoto_smoke_stdout.txt"
    stdout_path.write_text(completed.stdout, encoding="utf-8")
    rows = parse_gyoto_rows(completed.stdout)
    if len(rows) != 3:
        raise PreparationError("Gyoto smoke did not return three refinement rows")
    finest = rows[-1]
    expected_ids = [f"smoke_L{index}" for index in range(3)]
    if [row["id"] for row in rows] != expected_ids:
        raise PreparationError(
            "Gyoto smoke returned an unexpected or reordered refinement set"
        )
    for row in rows:
        if row["status"] != 1:
            raise PreparationError(
                f"Gyoto smoke failed to hit the annulus at {row['id']}: {row}"
            )
        if not (
            6.0 < row["eventRadiusM"] < 80.0
            and abs(row["eventThetaRad"] - 0.5 * math.pi) <= 1.0e-10
            and 0.0 < row["gFactor"] < 2.0
            and 0.0 <= row["muEmit"] <= 1.0
            and abs(row["initialNull"]) <= 2.0e-12
            and abs(row["eventNull"]) <= 2.0e-8
            and relative_drift(
                row["initialEnergy"], row["eventEnergy"]
            ) <= 2.0e-8
            and relative_drift(
                row["initialAngularMomentum"],
                row["eventAngularMomentum"],
            ) <= 2.0e-8
        ):
            raise PreparationError(f"Gyoto smoke invariant gate failed: {row}")
    coarse_medium = abs(rows[0]["eventRadiusM"] - rows[1]["eventRadiusM"])
    medium_fine = abs(rows[1]["eventRadiusM"] - rows[2]["eventRadiusM"])
    g_medium_fine = relative_drift(
        rows[1]["gFactor"], rows[2]["gFactor"]
    )
    mu_medium_fine = abs(rows[1]["muEmit"] - rows[2]["muEmit"])
    if medium_fine > max(1.1 * coarse_medium, 2.0e-10):
        raise PreparationError("Gyoto smoke radius does not refine monotonically")
    if g_medium_fine > 2.0e-10 or mu_medium_fine > 2.0e-10:
        raise PreparationError(
            "Gyoto smoke transfer observables do not refine at the frozen cap"
        )
    orbit_sign_g_errors: list[float] = []
    for row in rows:
        radius = float(row["eventRadiusM"])
        energy = float(row["initialEnergy"])
        angular_momentum = float(row["initialAngularMomentum"])
        if abs(angular_momentum) <= 1.0e-6:
            raise PreparationError(
                "Gyoto orbit-sign smoke unexpectedly has zero angular momentum"
            )
        emitter_ut = 1.0 / math.sqrt(1.0 - 3.0 / radius)
        renderer_omega = -(radius ** -1.5)
        emitted_frequency = emitter_ut * (
            energy - renderer_omega * angular_momentum
        )
        expected_g = 1.0 / emitted_frequency
        orbit_sign_g_errors.append(abs(float(row["gFactor"]) - expected_g))
    orbit_sign_g_max_abs = max(orbit_sign_g_errors)
    if orbit_sign_g_max_abs > 2.0e-12:
        raise PreparationError(
            "Gyoto smoke emitter orbit sign disagrees with the independent "
            "Schwarzschild contraction oracle"
        )

    coplanar_line = " ".join(
        [
            "coplanar_rejection",
            "100", f"{0.5 * math.pi:.17g}", "0", "0",
            "6", "80", "300",
            f"{GYOTO_CAPTURE_CERTIFICATE_R_M:.17g}",
            "-1000", "0.01",
            *(f"{value:.17g}" for value in n),
        ]
    )
    coplanar_completed = run([binary], input_text=coplanar_line + "\n")
    coplanar_path = out_dir / "gyoto_coplanar_rejection_stdout.txt"
    coplanar_path.write_text(coplanar_completed.stdout, encoding="utf-8")
    coplanar_rows = parse_gyoto_rows(coplanar_completed.stdout)
    if (
        len(coplanar_rows) != 1
        or coplanar_rows[0]["id"] != "coplanar_rejection"
        or coplanar_rows[0]["status"] != 4
        or coplanar_rows[0]["storedStates"] != 0
    ):
        raise PreparationError(
            "Gyoto harness did not fail closed on the excluded coplanar domain"
        )

    capture_line = " ".join(
        [
            "capture_certificate",
            "100", f"{0.25 * math.pi:.17g}", "0", "0",
            "6", "80", "300",
            f"{GYOTO_CAPTURE_CERTIFICATE_R_M:.17g}",
            "-400", "0.01", "0", "0", "-1",
        ]
    )
    capture_completed = run([binary], input_text=capture_line + "\n")
    capture_path = out_dir / "gyoto_capture_certificate_stdout.txt"
    capture_path.write_text(capture_completed.stdout, encoding="utf-8")
    capture_rows = parse_gyoto_rows(capture_completed.stdout)
    if (
        len(capture_rows) != 1
        or capture_rows[0]["id"] != "capture_certificate"
        or capture_rows[0]["status"] != 2
        or abs(
            float(capture_rows[0]["eventRadiusM"])
            - GYOTO_CAPTURE_CERTIFICATE_R_M
        )
        > 2.0e-10
    ):
        raise PreparationError(
            "Gyoto inward capture-certificate smoke did not classify capture"
        )
    return {
        "input": input_text.splitlines(),
        "inputSHA256": sha256_bytes(input_text.encode("ascii")),
        "stdout": str(stdout_path),
        "stdoutSHA256": sha256_file(stdout_path),
        "rows": rows,
        "fineEventRadiusM": finest["eventRadiusM"],
        "radiusCoarseMediumAbsM": coarse_medium,
        "radiusMediumFineAbsM": medium_fine,
        "gFactorMediumFineRelative": g_medium_fine,
        "muEmitMediumFineAbs": mu_medium_fine,
        "orbitSignOracleGMaxAbs": orbit_sign_g_max_abs,
        "orbitSignAngularMomentumNonzero": True,
        "coplanarRejection": {
            "input": coplanar_line,
            "stdout": str(coplanar_path),
            "stdoutSHA256": sha256_file(coplanar_path),
            "row": coplanar_rows[0],
            "passed": True,
        },
        "captureCertificate": {
            "radiusM": GYOTO_CAPTURE_CERTIFICATE_R_M,
            "notAHorizonEvent": True,
            "input": capture_line,
            "stdout": str(capture_path),
            "stdoutSHA256": sha256_file(capture_path),
            "row": capture_rows[0],
            "passed": True,
        },
        "passed": True,
    }


def production_mdot_kg_s(
    mass_kg: float, mdot_edd: float, efficiency: float
) -> float:
    return (
        mdot_edd
        * 4.0
        * math.pi
        * GRAVITATIONAL
        * mass_kg
        / (efficiency * KAPPA_ES_SI * LIGHT)
    )


def sim5_mdot_parameter(
    mass_kg: float, mdot_edd: float, efficiency: float
) -> float:
    mass_solar = mass_kg / SOLAR_MASS_KG
    physical_g_s = (
        production_mdot_kg_s(mass_kg, mdot_edd, efficiency) * 1000.0
    )
    return physical_g_s / (
        mass_solar * SIM5_MDOT_EDD_G_S_PER_SOLAR_MASS
    )


def sim5_smoke(
    binary: Path, radius_m: float, out_dir: Path
) -> dict[str, Any]:
    mass_kg = 10.0 * SOLAR_MASS_KG
    mdot_edd = 0.1
    efficiency = 1.0 - math.sqrt(8.0 / 9.0)
    mdot_sim5 = sim5_mdot_parameter(mass_kg, mdot_edd, efficiency)
    input_text = (
        f"10 {mdot_sim5:.17g} 0 6 {radius_m:.17g}\n"
        f"10 {mdot_sim5:.17g} 0 6 10\n"
    )
    completed = run([binary], input_text=input_text)
    stdout_path = out_dir / "sim5_smoke_stdout.txt"
    stdout_path.write_text(completed.stdout, encoding="utf-8")
    rows = parse_sim5_rows(completed.stdout)
    if len(rows) != 2 or any(
        not math.isfinite(row["fluxErgCmMinus2SMinus1"])
        or row["fluxErgCmMinus2SMinus1"] <= 0.0
        for row in rows
    ):
        raise PreparationError("SIM5 smoke returned nonpositive/nonfinite flux")
    expected_state = {
        "storedMassSolar": float(np.float32(10.0)),
        "storedMdotEdd": float(np.float32(mdot_sim5)),
        "storedSpin": float(np.float32(0.0)),
        "storedInnerRadiusM": float(np.float32(6.0)),
    }
    if any(
        row[key] != expected
        for row in rows
        for key, expected in expected_state.items()
    ):
        raise PreparationError(
            "SIM5 smoke did not retain the requested binary32 source state"
        )
    requested_radii = (radius_m, 10.0)
    if any(
        row["radiusM"] != expected
        for row, expected in zip(rows, requested_radii)
    ):
        raise PreparationError("SIM5 smoke evaluated an unexpected radius")
    return {
        "input": input_text.splitlines(),
        "inputSHA256": sha256_bytes(input_text.encode("ascii")),
        "stdout": str(stdout_path),
        "stdoutSHA256": sha256_file(stdout_path),
        "massKg": mass_kg,
        "massSolar": 10.0,
        "mdotEdd": mdot_edd,
        "radiativeEfficiency": efficiency,
        "physicalMdotKgPerS": production_mdot_kg_s(
            mass_kg, mdot_edd, efficiency
        ),
        "sim5MdotParameter": mdot_sim5,
        "expectedStoredBinary32State": expected_state,
        "storedBinary32StateMatches": True,
        "rows": rows,
        "fineGyotoRadiusFluxSIWPerM2":
            rows[0]["fluxErgCmMinus2SMinus1"] * SIM5_CGS_TO_SI_FLUX,
        "passed": True,
    }


def pixel_solid_angles(width: int, height: int, fov_deg: float) -> np.ndarray:
    d = width / (2.0 * math.tan(math.radians(fov_deg) * 0.5))
    x = (np.arange(width + 1, dtype=np.float64) - 0.5 * width) / d
    y = (np.arange(height + 1, dtype=np.float64) - 0.5 * height) / d
    xx, yy = np.meshgrid(x, y)
    primitive = np.arctan2(
        xx * yy, np.sqrt(1.0 + xx * xx + yy * yy)
    )
    result = (
        primitive[1:, 1:]
        - primitive[:-1, 1:]
        - primitive[1:, :-1]
        + primitive[:-1, :-1]
    )
    if np.any(~np.isfinite(result)) or np.any(result <= 0.0):
        raise ValueError("pixel solid-angle grid is invalid")
    return result


def photon_planck_per_kev(
    energy_kev: np.ndarray, temperature_k: np.ndarray
) -> np.ndarray:
    energy_j = np.asarray(energy_kev, dtype=np.float64)[None, :] * KEV_J
    temperature = np.asarray(temperature_k, dtype=np.float64)[:, None]
    exponent = energy_j / (BOLTZMANN * temperature)
    inverse = np.empty_like(exponent)
    direct = exponent < 50.0
    inverse[direct] = 1.0 / np.expm1(exponent[direct])
    tail = np.exp(-exponent[~direct])
    inverse[~direct] = tail / (1.0 - tail)
    return (
        2.0
        * energy_j**2
        / (PLANCK**3 * LIGHT**2)
        * KEV_J
        * inverse
    )


def bin_average_planck_mixture(
    temperature_k: np.ndarray,
    angular_weight_sr: np.ndarray,
    energy_edges_kev: np.ndarray,
    order: int,
) -> np.ndarray:
    if order not in {4, 8}:
        raise ValueError("only frozen spectral orders 4 and 8 are accepted")
    temperature = np.asarray(temperature_k, dtype=np.float64).reshape(-1)
    angular = np.asarray(angular_weight_sr, dtype=np.float64).reshape(-1)
    edges = np.asarray(energy_edges_kev, dtype=np.float64)
    if not (
        temperature.size == angular.size
        and temperature.size > 0
        and np.all(np.isfinite(temperature))
        and np.all(temperature > 0.0)
        and np.all(np.isfinite(angular))
        and np.all(angular >= 0.0)
        and edges.ndim == 1
        and edges.size >= 3
        and np.all(np.isfinite(edges))
        and np.all(edges > 0.0)
        and np.all(np.diff(edges) > 0.0)
    ):
        raise ValueError("invalid Planck-mixture bin inputs")
    midpoint = 0.5 * (edges[:-1] + edges[1:])
    half = 0.5 * (edges[1:] - edges[:-1])
    nodes, weights = np.polynomial.legendre.leggauss(order)
    result = np.zeros(midpoint.size, dtype=np.float64)
    for node, weight in zip(nodes, weights):
        energy = midpoint + node * half
        radiance = photon_planck_per_kev(energy, temperature)
        result += 0.5 * weight * np.sum(
            radiance * angular[:, None], axis=0
        )
    return result


def outer_taper(radius_m: np.ndarray | float, r_in: float, r_out: float) -> np.ndarray:
    radius = np.asarray(radius_m, dtype=np.float64)
    u = np.clip((radius - r_in) / (r_out - r_in), 0.0, 1.0)
    t = np.clip((u - 0.80) / 0.20, 0.0, 1.0)
    smooth = t * t * (3.0 - 2.0 * t)
    return 1.0 - smooth


def spectrum_agreement(
    production: np.ndarray,
    external: np.ndarray,
    *,
    bin_widths: np.ndarray,
    per_bin_limit: float,
    integrated_limit: float,
) -> dict[str, Any]:
    production = np.asarray(production, dtype=np.float64)
    external = np.asarray(external, dtype=np.float64)
    widths = np.asarray(bin_widths, dtype=np.float64)
    if (
        production.shape != external.shape
        or widths.shape != external.shape
        or production.ndim != 1
        or production.size == 0
        or np.any(~np.isfinite(production))
        or np.any(~np.isfinite(external))
        or np.any(~np.isfinite(widths))
        or np.any(widths <= 0.0)
        or np.any(production < 0.0)
        or np.any(external < 0.0)
    ):
        return {
            "passed": False,
            "reason": "invalid spectrum arrays",
        }
    peak = float(np.max(external))
    if not peak > 0.0:
        return {"passed": False, "reason": "external spectrum has no signal"}
    significant = external >= 1.0e-8 * peak
    relative = np.zeros_like(external)
    relative[significant] = (
        np.abs(production[significant] - external[significant])
        / external[significant]
    )
    production_integral = float(np.sum(production * widths))
    external_integral = float(np.sum(external * widths))
    integrated_relative = abs(
        production_integral - external_integral
    ) / external_integral
    max_relative = float(np.max(relative[significant]))
    passed = (
        max_relative <= per_bin_limit
        and integrated_relative <= integrated_limit
    )
    return {
        "maxSignificantBinRelative": max_relative,
        "integratedRelative": integrated_relative,
        "significantBinCount": int(np.count_nonzero(significant)),
        "perBinLimit": per_bin_limit,
        "integratedLimit": integrated_limit,
        "passed": passed,
    }


def self_test(contract: dict[str, Any]) -> dict[str, Any]:
    thresholds = contract["hardThresholds"]
    omega = pixel_solid_angles(173, 91, 37.0)
    tan_x = math.tan(math.radians(37.0) * 0.5)
    tan_y = tan_x * 91.0 / 173.0
    closed = 4.0 * math.atan2(
        tan_x * tan_y, math.sqrt(1.0 + tan_x * tan_x + tan_y * tan_y)
    )
    omega_error = abs(float(np.sum(omega)) - closed)

    limb_integral = 2.0 * (0.5 / 2.0 + 0.75 / 3.0)
    old_limb_integral = 2.0 * (0.4 / 2.0 + 0.6 / 3.0)
    taper_probes = outer_taper(
        np.asarray([6.0, 65.2, 70.0, 80.0]), 6.0, 80.0
    )

    mass_kg = 10.0 * SOLAR_MASS_KG
    efficiency = 1.0 - math.sqrt(8.0 / 9.0)
    mdot_sim5 = sim5_mdot_parameter(mass_kg, 0.1, efficiency)
    mdot_direct = (
        production_mdot_kg_s(mass_kg, 0.1, efficiency)
        * 1000.0
        / (10.0 * SIM5_MDOT_EDD_G_S_PER_SOLAR_MASS)
    )
    mdot_mapping_relative = abs(mdot_sim5 - mdot_direct) / mdot_direct

    edges = np.geomspace(0.1, 10.0, 129)
    temperatures = np.asarray([3.0e6, 8.0e6, 1.5e7])
    angular = np.asarray([2.0e-10, 1.0e-10, 5.0e-11])
    order4 = bin_average_planck_mixture(
        temperatures, angular, edges, 4
    )
    order8 = bin_average_planck_mixture(
        temperatures, angular, edges, 8
    )
    quadrature_relative = float(
        np.max(np.abs(order4 - order8) / np.maximum(order8, 1.0e-300))
    )

    baseline_score = spectrum_agreement(
        order8,
        order8,
        bin_widths=np.diff(edges),
        per_bin_limit=float(thresholds["fineSpectrumMaxRelative"]),
        integrated_limit=float(
            thresholds["fineIntegratedPhotonFluxRelative"]
        ),
    )
    perturbed = order8.copy()
    significant_indices = np.flatnonzero(order8 >= 1.0e-8 * np.max(order8))
    perturbed[int(significant_indices[len(significant_indices) // 2])] *= 1.02
    perturbed_score = spectrum_agreement(
        perturbed,
        order8,
        bin_widths=np.diff(edges),
        per_bin_limit=float(thresholds["fineSpectrumMaxRelative"]),
        integrated_limit=float(
            thresholds["fineIntegratedPhotonFluxRelative"]
        ),
    )
    fitted = order8 * 1.01
    fitted_score = spectrum_agreement(
        fitted,
        order8,
        bin_widths=np.diff(edges),
        per_bin_limit=float(thresholds["fineSpectrumMaxRelative"]),
        integrated_limit=float(
            thresholds["fineIntegratedPhotonFluxRelative"]
        ),
    )
    terminal_reference = np.asarray([1, 2, 3, 1, 3], dtype=np.int64)
    terminal_mutant = terminal_reference.copy()
    terminal_mutant[2] = 1
    terminal_mutation_rejected = bool(
        np.count_nonzero(terminal_mutant != terminal_reference) > 0
    )
    taper_removed_signal = np.asarray([1.0, 0.6, 0.2]) * outer_taper(
        np.asarray([20.0, 70.0, 79.0]), 6.0, 80.0
    )
    taper_removed_mutant = np.asarray([1.0, 0.6, 0.2])
    taper_mutation_rejected = not np.allclose(
        taper_removed_signal, taper_removed_mutant, rtol=1.0e-12, atol=0.0
    )
    orbit_radius = 10.892049401548432
    orbit_energy = 0.9899494936611666
    orbit_lz = -3.5355339059327373
    orbit_ut = 1.0 / math.sqrt(1.0 - 3.0 / orbit_radius)
    renderer_omega = -(orbit_radius ** -1.5)
    renderer_g = 1.0 / (
        orbit_ut * (orbit_energy - renderer_omega * orbit_lz)
    )
    sign_mutant_g = 1.0 / (
        orbit_ut * (orbit_energy + renderer_omega * orbit_lz)
    )
    orbit_sign_mutation_rejected = abs(renderer_g - sign_mutant_g) > 0.1
    fractional_integer_rejected = False
    try:
        parse_gyoto_rows(
            "fractional 1.9 2.9 3.9 0 0 0 0 0 0 0 0 0 0 0 0\n"
        )
    except PreparationError:
        fractional_integer_rejected = True
    expected_production_integrator = [
        {"width": 12, "height": 8, "hM": 0.04},
        {"width": 12, "height": 8, "hM": 0.02},
        {"width": 12, "height": 8, "hM": 0.01},
    ]
    expected_production_pixel = [
        {"width": 48, "height": 32, "hM": 0.01},
        {"width": 96, "height": 64, "hM": 0.01},
        {"width": 192, "height": 128, "hM": 0.01},
    ]
    expected_external_pixel = [
        {"width": row["width"], "height": row["height"], "gyotoStepM": 0.01}
        for row in expected_production_pixel
    ]

    gates = {
        "contract_canonical_digest_exact":
            canonical_sha256(contract) == CONTRACT_CANONICAL_SHA256,
        "contract_schema_exact":
            contract.get("schema")
            == "blackhole-nt-finite-observer-gyoto-sim5-contract-v1",
        "claim_profile_exact":
            contract.get("claimProfile") == CLAIM_PROFILE,
        "external_pins_and_source_hashes_exact":
            contract["externalStack"]["gyoto"]["sourceURL"] == GYOTO_URL
            and contract["externalStack"]["gyoto"]["revision"]
            == GYOTO_COMMIT
            and contract["externalStack"]["gyoto"]["gitArchiveTarSHA256"]
            == GYOTO_ARCHIVE_SHA256
            and contract["externalStack"]["gyoto"]["sourceFiles"]
            == GYOTO_SOURCE_SHA256
            and contract["externalStack"]["sim5"]["sourceURL"] == SIM5_URL
            and contract["externalStack"]["sim5"]["revision"] == SIM5_COMMIT
            and contract["externalStack"]["sim5"]["gitArchiveTarSHA256"]
            == SIM5_ARCHIVE_SHA256
            and contract["externalStack"]["sim5"]["sourceFiles"]
            == SIM5_SOURCE_SHA256,
        "source_physics_contract_exact":
            contract["source"]["innerRadiusM"] == 6.0
            and contract["source"]["outerRadiusM"] == "2*rcp"
            and contract["source"]["outerTaper"]
            == "1-smoothstep(0.80,1.00,(r-r_in)/(r_out-r_in))"
            and contract["source"]["temperaturePolicy"]
            == (
                "F_tapered(r)=F_SIM5(r)*outerTaper(r); "
                "T_eff=(F_tapered/sigma_SB)^(1/4)"
            )
            and contract["source"]["limbLaw"]
            == "L(mu)=0.5+0.75*mu; 2*integral_0^1 mu L(mu) dmu=1"
            and contract["source"]["colorCorrectionFactor"] == F_COL
            and contract["source"]["radiativeEfficiency"]
            == "1-sqrt(8/9)"
            and contract["source"]["returningRadiation"] is False,
        "radiometry_contract_exact":
            contract["radiometry"]["outputUnit"]
            == "photons m^-2 s^-1 keV^-1 at the finite observer"
            and contract["radiometry"]["specificIntensity"]
            == "f_col^-4 L(mu_emit) B_E(E_obs,g f_col T_eff)"
            and contract["radiometry"]["pixelFlux"]
            == "specific intensity times the exact pixel solid angle"
            and contract["radiometry"]["normalizationFitted"] is False,
        "observer_domain_contract_exact":
            contract["observer"]["screen"]
            == (
                "renderer pinhole pixel centers with exact rectangular "
                "pixel solid angles"
            )
            and contract["observer"]["excludedDomains"]
            == [
                "observer at or inside r=2M",
                "numerically coplanar zero-thickness observer/disk geometry "
                "with abs(cos(theta_obs)) < 1e-12",
                "axis-conditioned camera orientation",
                "moving/worldline observer",
                "finite aperture",
            ],
        "hard_thresholds_exact":
            thresholds == EXPECTED_HARD_THRESHOLDS,
        "frozen_ladders_exact":
            contract["requiredProductionLadders"]["integrator"]
            == expected_production_integrator
            and contract["requiredProductionLadders"]["pixelQuadrature"]
            == expected_production_pixel
            and contract["requiredProductionLadders"]["sharedFineRun"] is False
            and contract["requiredProductionLadders"]["directComparisonRun"][
                "width"
            ]
            == 24
            and contract["requiredProductionLadders"]["directComparisonRun"][
                "height"
            ]
            == 16
            and contract["requiredProductionLadders"]["directComparisonRun"][
                "hM"
            ]
            == 0.01
            and contract["requiredProductionLadders"][
                "highResolutionValidityGuard"
            ]["width"]
            == 384
            and contract["requiredProductionLadders"][
                "highResolutionValidityGuard"
            ]["height"]
            == 256
            and contract["requiredProductionLadders"][
                "highResolutionValidityGuard"
            ]["hM"]
            == 0.01
            and contract["requiredProductionLadders"][
                "highResolutionValidityGuard"
            ]["requiredPhysicalTerminalCount"]
            == 98_304
            and contract["requiredExternalLadders"]["gyotoIntegratorSteps"]
            == [0.04, 0.02, 0.01]
            and contract["requiredExternalLadders"]["pixelQuadrature"]
            == expected_external_pixel,
        "frozen_corpus_exact":
            contract["frozenCorpus"]["massKg"] == MASS_KG
            and contract["frozenCorpus"]["mdotEdd"] == MDOT_EDD
            and contract["frozenCorpus"]["observerEventBLM"]
            == [
                0.0,
                OBSERVER_R_M,
                OBSERVER_INCLINATION_RAD,
                OBSERVER_PHI_RAD,
            ]
            and contract["frozenCorpus"]["cameraPositionRs"]
            == [CAMERA_X_RS, CAMERA_Y_RS, CAMERA_Z_RS]
            and contract["frozenCorpus"]["fovDegrees"] == FOV_DEG
            and contract["frozenCorpus"]["rendererMaxSteps"] == MAX_STEPS
            and contract["frozenCorpus"]["rendererKerrTolerance"] == KERR_TOL
            and contract["frozenCorpus"]["gyotoEscapeRadiusM"]
            == GYOTO_ESCAPE_R_M
            and contract["frozenCorpus"]["gyotoCaptureCertificateRadiusM"]
            == GYOTO_CAPTURE_CERTIFICATE_R_M
            and contract["frozenCorpus"]["gyotoCoplanarCosineMinimum"]
            == GYOTO_COPLANAR_COS_MIN
            and contract["frozenCorpus"]["gyotoPastTimeLimitM"]
            == GYOTO_T_LIMIT_M
            and contract["frozenCorpus"]["terminalCaptureProbe"]
            == {
                "width": 1,
                "height": 1,
                "hM": 0.01,
                "expectedRendererAndGyotoTerminal": 2,
            },
        "production_identity_is_fail_closed":
            contract["productionProductIdentity"]["required"] is True
            and contract["productionProductIdentity"]["metalMathMode"]
            == "safe-precise"
            and contract["productionProductIdentity"][
                "packedABIValidationRequired"
            ]
            is True
            and contract["productionProductIdentity"][
                "inheritedMetallibOverrideAllowed"
            ]
            is False,
        "contract_preparation_cannot_promote":
            contract["promotionPolicy"]["preparationOrSelfTestCanPromote"]
            is False
            and contract["promotionPolicy"]["missingProductionLadderCanPromote"]
            is False
            and contract["promotionPolicy"]["missingExternalExecutionCanPromote"]
            is False
            and contract["promotionPolicy"][
                "currentEvidenceValidatorAdoptsThisContract"
            ]
            is False
            and contract["promotionPolicy"]["nt1PromotionPassed"] is False
            and contract["promotionPolicy"]["scientificPromotionPassed"]
            is False,
        "pixel_solid_angle_telescopes": omega_error <= 2.0e-15,
        "limb_law_has_unit_one_face_flux":
            abs(limb_integral - 1.0) <= 2.0e-16,
        "old_unnormalized_limb_is_detected":
            abs(old_limb_integral - 1.0) > 0.1,
        "outer_taper_boundaries_exact":
            abs(float(taper_probes[0]) - 1.0) <= 1.0e-15
            and abs(float(taper_probes[-1])) <= 1.0e-15,
        "mass_accretion_unit_mapping_closes":
            mdot_mapping_relative <= 2.0e-15,
        "spectral_order4_to8_refines":
            quadrature_relative
            <= float(thresholds["spectralOrder4To8Relative"]),
        "identical_absolute_spectra_pass": baseline_score["passed"] is True,
        "perturbed_spectrum_rejected": perturbed_score["passed"] is False,
        "fitted_normalization_rejected": fitted_score["passed"] is False,
        "outer_taper_removal_rejected": taper_mutation_rejected,
        "terminal_class_mutation_rejected": terminal_mutation_rejected,
        "gyoto_emitter_orbit_sign_mutation_rejected":
            orbit_sign_mutation_rejected,
        "gyoto_fractional_integer_fields_rejected":
            fractional_integer_rejected,
    }
    mutations = [
        {
            "id": "PERTURBED_SPECTRUM_REJECTED",
            "status": "REJECTED"
            if gates["perturbed_spectrum_rejected"] else "NOT-REJECTED",
        },
        {
            "id": "FITTED_NORMALIZATION_REJECTED",
            "status": "REJECTED"
            if gates["fitted_normalization_rejected"] else "NOT-REJECTED",
        },
        {
            "id": "UNNORMALIZED_LIMB_LAW_REJECTED",
            "status": "REJECTED"
            if gates["old_unnormalized_limb_is_detected"]
            else "NOT-REJECTED",
        },
        {
            "id": "OUTER_TAPER_REMOVAL_REJECTED",
            "status": "REJECTED"
            if gates["outer_taper_removal_rejected"] else "NOT-REJECTED",
        },
        {
            "id": "TERMINAL_CLASS_MUTATION_REJECTED",
            "status": "REJECTED"
            if gates["terminal_class_mutation_rejected"] else "NOT-REJECTED",
        },
        {
            "id": "GYOTO_EMITTER_ORBIT_SIGN_MUTATION_REJECTED",
            "status": "REJECTED"
            if gates["gyoto_emitter_orbit_sign_mutation_rejected"]
            else "NOT-REJECTED",
        },
        {
            "id": "GYOTO_FRACTIONAL_INTEGER_FIELDS_REJECTED",
            "status": "REJECTED"
            if gates["gyoto_fractional_integer_fields_rejected"]
            else "NOT-REJECTED",
        },
    ]
    declared_mutations = set(contract["requiredMutationControls"])
    actual_mutations = {row["id"] for row in mutations}
    gates["mutation_id_set_exact"] = actual_mutations == declared_mutations
    return {
        "pixelSolidAngleAbsoluteErrorSr": omega_error,
        "limbHemisphericFluxRatio": limb_integral,
        "legacyLimbHemisphericFluxRatio": old_limb_integral,
        "outerTaperProbes": taper_probes.tolist(),
        "sim5MdotParameter": mdot_sim5,
        "mdotMappingRelativeError": mdot_mapping_relative,
        "spectralOrder4To8MaxRelative": quadrature_relative,
        "baselineSpectrumScore": baseline_score,
        "perturbedSpectrumScore": perturbed_score,
        "fittedNormalizationScore": fitted_score,
        "orbitSignOracle": {
            "radiusM": orbit_radius,
            "energy": orbit_energy,
            "angularMomentum": orbit_lz,
            "rendererSignedG": renderer_g,
            "signMutantG": sign_mutant_g,
            "absoluteSeparation": abs(renderer_g - sign_mutant_g),
        },
        "mutationControls": mutations,
        "gates": gates,
        "passed": all(gates.values()),
    }


def host_provenance(args: argparse.Namespace) -> dict[str, Any]:
    return {
        "platform": platform.platform(),
        "machine": platform.machine(),
        "pythonExecutable": str(Path(sys.executable).resolve()),
        "pythonVersion": platform.python_version(),
        "clangxx": args.clangxx,
        "clangxxVersion": run([args.clangxx, "--version"]).stdout.splitlines(),
        "clang": args.clang,
        "clangVersion": run([args.clang, "--version"]).stdout.splitlines(),
    }


def preparation(args: argparse.Namespace, out_dir: Path) -> dict[str, Any]:
    gyoto = verify_git_checkout(
        root=args.gyoto_root,
        url=GYOTO_URL,
        commit=GYOTO_COMMIT,
        archive_sha256=GYOTO_ARCHIVE_SHA256,
        source_sha256=GYOTO_SOURCE_SHA256,
        name="Gyoto",
    )
    sim5 = verify_git_checkout(
        root=args.sim5_root,
        url=SIM5_URL,
        commit=SIM5_COMMIT,
        archive_sha256=SIM5_ARCHIVE_SHA256,
        source_sha256=SIM5_SOURCE_SHA256,
        name="SIM5",
    )
    gyoto_binary, gyoto_command, gyoto_artifacts = compile_gyoto_harness(
        args, out_dir
    )
    sim5_binary, sim5_command, sim5_artifacts = build_sim5_harness(
        args.sim5_root, out_dir, args.clang
    )
    gyoto_probe = gyoto_smoke(gyoto_binary, out_dir)
    sim5_probe = sim5_smoke(
        sim5_binary, float(gyoto_probe["fineEventRadiusM"]), out_dir
    )
    gates = {
        "gyoto_revision_and_source_hashes_exact": True,
        "sim5_revision_and_source_hashes_exact": True,
        "gyoto_external_harness_compiled": Path(gyoto_binary).is_file(),
        "sim5_external_harness_compiled": Path(sim5_binary).is_file(),
        "gyoto_finite_observer_smoke_passed": gyoto_probe["passed"],
        "sim5_local_flux_smoke_passed": sim5_probe["passed"],
        "external_responsibilities_are_separate":
            gyoto_binary != sim5_binary,
        "production_renderer_not_executed": True,
        "preparation_cannot_promote": True,
    }
    return {
        "gyoto": gyoto,
        "sim5": sim5,
        "gyotoHarness": {
            **gyoto_artifacts,
            "compileCommand": gyoto_command,
        },
        "sim5Harness": {
            **sim5_artifacts,
            "compileCommand": sim5_command,
        },
        "gyotoSmoke": gyoto_probe,
        "sim5Smoke": sim5_probe,
        "gates": gates,
        "passed": all(gates.values()),
    }


def renderer_source_ledger() -> dict[str, Any]:
    if not PAIR_INPUTS.is_file() or PAIR_INPUTS.is_symlink():
        raise PreparationError(f"renderer source list is invalid: {PAIR_INPUTS}")
    raw_entries = PAIR_INPUTS.read_text(encoding="utf-8").splitlines()
    if (
        not raw_entries
        or any(not entry for entry in raw_entries)
        or raw_entries != sorted(raw_entries)
        or len(raw_entries) != len(set(raw_entries))
    ):
        raise PreparationError(
            "renderer product-pair source list must be nonempty, sorted, "
            "unique, and contain no blank entries"
        )
    prefix = "$(SRCROOT)/"
    allowed_special = {
        "Blackhole.xcodeproj/project.pbxproj",
        "scripts/renderer_product_pair_inputs.xcfilelist",
        "scripts/write_renderer_product_pair_manifest.sh",
    }
    relative_paths: list[str] = []
    for entry in raw_entries:
        if not entry.startswith(prefix):
            raise PreparationError(
                f"renderer source entry is outside SRCROOT: {entry}"
            )
        relative = entry[len(prefix):]
        path = ROOT / relative
        if (
            ".." in Path(relative).parts
            or (
                relative not in allowed_special
                and not (
                    relative.startswith("Blackhole/")
                    and path.suffix.lower() in {".swift", ".metal", ".metalh"}
                )
            )
            or not path.is_file()
            or path.is_symlink()
            or ROOT not in path.resolve().parents
        ):
            raise PreparationError(f"invalid renderer source entry: {relative}")
        relative_paths.append(relative)
    actual = set(allowed_special)
    actual.update(
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "Blackhole").rglob("*")
        if path.is_file()
        and path.suffix.lower() in {".swift", ".metal", ".metalh"}
    )
    if set(relative_paths) != actual:
        raise PreparationError(
            "renderer product-pair source list is incomplete; "
            f"missing={sorted(actual - set(relative_paths))}, "
            f"extra={sorted(set(relative_paths) - actual)}"
        )
    rows: list[dict[str, Any]] = []
    aggregate = hashlib.sha256()
    for relative in relative_paths:
        path = ROOT / relative
        digest = sha256_file(path)
        size = path.stat().st_size
        rows.append({"path": relative, "sha256": digest, "bytes": size})
        aggregate.update(relative.encode("utf-8"))
        aggregate.update(b"\0")
        aggregate.update(digest.encode("ascii"))
        aggregate.update(b"\0")
        aggregate.update(str(size).encode("ascii"))
        aggregate.update(b"\n")
    return {
        "selection": SOURCE_SELECTION,
        "fileList": str(PAIR_INPUTS),
        "fileCount": len(rows),
        "aggregateSHA256": aggregate.hexdigest(),
        "files": rows,
    }


def renderer_product_state(
    binary: Path,
    *,
    expected_binary_sha256: str,
    expected_metallib_sha256: str,
    expected_manifest_sha256: str,
) -> dict[str, Any]:
    binary = binary.expanduser().resolve()
    metallib = binary.parent / "default.metallib"
    manifest_path = binary.parent / "renderer_product_pair_v1.json"
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise PreparationError(f"renderer missing or not executable: {binary}")
    if not metallib.is_file() or metallib.stat().st_size == 0:
        raise PreparationError(f"adjacent metallib missing or empty: {metallib}")
    if not manifest_path.is_file() or manifest_path.stat().st_size == 0:
        raise PreparationError(
            f"adjacent renderer pair manifest missing or empty: {manifest_path}"
        )
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise PreparationError(
            f"renderer pair manifest is invalid JSON: {error}"
        ) from error
    source = renderer_source_ledger()
    binary_hash = sha256_file(binary)
    metallib_hash = sha256_file(metallib)
    manifest_hash = sha256_file(manifest_path)
    expected_hashes = {
        "binary": expected_binary_sha256,
        "metallib": expected_metallib_sha256,
        "pairManifest": expected_manifest_sha256,
    }
    observed_hashes = {
        "binary": binary_hash,
        "metallib": metallib_hash,
        "pairManifest": manifest_hash,
    }
    if observed_hashes != expected_hashes:
        raise PreparationError(
            "renderer product hashes differ from predeclared CLI hashes: "
            f"expected={expected_hashes}; observed={observed_hashes}"
        )
    required_manifest: dict[str, Any] = {
        "schema": PAIR_SCHEMA,
        "executableFileName": binary.name,
        "executableSHA256": binary_hash,
        "metalLibraryFileName": metallib.name,
        "metalLibrarySHA256": metallib_hash,
        "metalLibraryLoadPolicy": "executable-adjacent-v1",
        "productPairPolicy": "adjacent-sha256-manifest-v1",
        "metalMathMode": "safe-precise",
        "sourceSelection": SOURCE_SELECTION,
        "sourceFileCount": source["fileCount"],
        "sourceAggregateSHA256": source["aggregateSHA256"],
    }
    manifest_mismatch = {
        key: {"expected": expected, "observed": manifest.get(key)}
        for key, expected in required_manifest.items()
        if manifest.get(key) != expected
    }
    if manifest_mismatch:
        raise PreparationError(
            f"renderer pair manifest is stale/inconsistent: {manifest_mismatch}"
        )
    abi = run([binary, "--validate-packed-abi"])
    if "PackedParams ABI validation passed" not in abi.stdout:
        raise PreparationError("renderer packed ABI did not affirm validation")
    build_contract_result = run([binary, "--print-build-contract"])
    try:
        build_contract = json.loads(build_contract_result.stdout)
    except json.JSONDecodeError as error:
        raise PreparationError(
            f"renderer build contract is invalid JSON: {error}"
        ) from error
    required_build: dict[str, Any] = {
        "schema": BUILD_CONTRACT_SCHEMA,
        "packedABIValidated": True,
        "productPairManifestSHA256": manifest_hash,
        "executableSHA256": binary_hash,
        "metalLibrarySHA256": metallib_hash,
        "metalMathMode": "safe-precise",
        "sourceSelection": SOURCE_SELECTION,
        "sourceFileCount": source["fileCount"],
        "sourceAggregateSHA256": source["aggregateSHA256"],
    }
    build_mismatch = {
        key: {"expected": expected, "observed": build_contract.get(key)}
        for key, expected in required_build.items()
        if build_contract.get(key) != expected
    }
    if build_mismatch:
        raise PreparationError(
            f"renderer runtime build contract mismatch: {build_mismatch}"
        )
    return {
        "binary": str(binary),
        "binaryBytes": binary.stat().st_size,
        "binarySHA256": binary_hash,
        "metallib": str(metallib),
        "metallibBytes": metallib.stat().st_size,
        "metallibSHA256": metallib_hash,
        "pairManifest": str(manifest_path),
        "pairManifestBytes": manifest_path.stat().st_size,
        "pairManifestSHA256": manifest_hash,
        "pairManifestPayload": manifest,
        "runtimeBuildContract": build_contract,
        "packedABIStdout": abi.stdout.strip(),
        "source": source,
        "fresh": True,
    }


def renderer_snapshot(product: Mapping[str, Any]) -> dict[str, str]:
    paths = {
        "binary": Path(str(product["binary"])),
        "metallib": Path(str(product["metallib"])),
        "pairManifest": Path(str(product["pairManifest"])),
    }
    return {key: sha256_file(path) for key, path in paths.items()}


def render_command(
    binary: Path,
    collision_path: Path,
    image_path: Path,
    *,
    width: int,
    height: int,
    step_m: float,
) -> list[str]:
    return [
        str(binary),
        "--output", str(collision_path),
        "--image-out", str(image_path),
        "--debug",
        "--width", str(width),
        "--height", str(height),
        "--preset", "balanced",
        "--rcp", f"{RCP_RS:.17g}",
        "--camX", f"{CAMERA_X_RS:.17g}",
        "--camY", f"{CAMERA_Y_RS:.17g}",
        "--camZ", f"{CAMERA_Z_RS:.17g}",
        "--fov", f"{FOV_DEG:.17g}",
        "--roll", "0",
        "--maxSteps", str(MAX_STEPS),
        "--h", f"{step_m:.17g}",
        "--metric", "schwarzschild",
        "--spin", "0",
        "--kerr-substeps", "4",
        "--kerr-tol", f"{KERR_TOL:.17g}",
        "--observer-frame", "static",
        "--diskH", "0",
        "--disk-mode", "thin",
        "--disk-model", "flow",
        "--teff-model", "nt",
        "--bh-mass", f"{MASS_KG:.17g}",
        "--mdot-edd", f"{MDOT_EDD:.17g}",
        "--eta", f"{RADIATIVE_EFFICIENCY:.17g}",
        "--fcol", f"{F_COL:.17g}",
        "--r-in", "0",
        "--disk-orbital-boost", "1",
        "--disk-orbital-boost-inner", "1",
        "--disk-orbital-boost-outer", "1",
        "--disk-radial-drift", "0",
        "--disk-radial-drift-inner", "0",
        "--disk-radial-drift-outer", "0",
        "--disk-turbulence", "0",
        "--disk-turbulence-inner", "0",
        "--disk-turbulence-outer", "0",
        "--disk-plunge-floor", "0",
        "--disk-returning-rad", "0",
        "--disk-return-bounces", "1",
        "--disk-rt-steps", "0",
        "--disk-scattering-albedo", "0",
        "--disk-precision-texture", "0",
        "--disk-precision-clouds", "off",
        "--disk-cloud-coverage", "0",
        "--disk-cloud-optical-depth", "0",
        "--disk-cloud-porosity", "0",
        "--disk-cloud-shadow-strength", "0",
        "--visible-mode", "off",
        "--ray-bundle", "off",
        "--motion-blur-samples", "1",
        "--taa-samples", "1",
        "--trace-hdr-direct", "off",
        "--background", "off",
        "--presentation-mode", "scientific",
        "--look", "linear",
        "--realism-profile", "physical",
    ]


def metadata_contract(
    metadata: Mapping[str, Any],
    *,
    width: int,
    height: int,
    step_m: float,
    product: Mapping[str, Any],
) -> dict[str, bool]:
    event = metadata.get("observerEventBL")
    return {
        "dimensions_exact":
            metadata.get("width") == width
            and metadata.get("height") == height,
        "camera_input_exact":
            float(metadata.get("camX", math.nan)) == CAMERA_X_RS
            and float(metadata.get("camY", math.nan)) == CAMERA_Y_RS
            and float(metadata.get("camZ", math.nan)) == CAMERA_Z_RS
            and float(metadata.get("fov", math.nan)) == FOV_DEG
            and float(metadata.get("roll", math.nan)) == 0.0,
        "finite_observer_event_exact":
            isinstance(event, list)
            and len(event) == 4
            and abs(float(event[0])) <= 1.0e-12
            and abs(float(event[1]) - OBSERVER_R_M) <= 2.0e-6
            and abs(float(event[2]) - OBSERVER_INCLINATION_RAD) <= 2.0e-7
            and abs(
                math.remainder(float(event[3]) - OBSERVER_PHI_RAD, 2.0 * math.pi)
            ) <= 2.0e-7,
        "static_schwarzschild_exact":
            metadata.get("metric") == "schwarzschild"
            and float(metadata.get("spin", math.nan)) == 0.0
            and metadata.get("observerFrameRequested") == "static"
            and metadata.get("observerFrameResolved") == "static",
        "observer_tetrad_valid":
            abs(float(metadata.get("observerUNormResidual", math.inf))) <= 1.0e-12
            and int(metadata.get("observerHandedness", 0)) == 1,
        "integrator_exact":
            abs(float(metadata.get("h", math.nan)) - step_m) <= 2.0e-9
            and int(metadata.get("maxSteps", -1)) == MAX_STEPS,
        "source_domain_exact":
            float(metadata.get("rcp", math.nan)) == RCP_RS
            and float(metadata.get("diskH", math.nan)) == 0.0
            and metadata.get("diskPhysicsMode") == "thin"
            and metadata.get("diskPhysicsImplementationID")
            == "legacy-thin-surface-v1"
            and metadata.get("diskModel") == "streamline_particles_v1",
        "physical_source_controls_exact":
            abs(float(metadata.get("observerMassSolar", math.nan)) - 10.0)
            <= 2.0e-6
            and abs(float(metadata.get("diskMdotEdd", math.nan)) - MDOT_EDD)
            <= 2.0e-8
            and abs(
                float(metadata.get("diskRadiativeEfficiency", math.nan))
                - RADIATIVE_EFFICIENCY
            )
            <= 2.0e-8
            and abs(float(metadata.get("diskColorFactor", math.nan)) - F_COL)
            <= 2.0e-7,
        "intrinsic_extras_disabled":
            metadata.get("diskAtlasEnabled") is False
            and metadata.get("diskVolumeEnabled") is False
            and float(metadata.get("diskReturningRad", math.nan)) == 0.0
            and float(metadata.get("diskPrecisionTexture", math.nan)) == 0.0
            and metadata.get("diskPrecisionClouds") is False
            and float(metadata.get("diskCloudCoverage", math.nan)) == 0.0
            and float(metadata.get("diskCloudOpticalDepth", math.nan)) == 0.0
            and float(metadata.get("diskCloudPorosity", math.nan)) == 0.0
            and float(metadata.get("diskCloudShadowStrength", math.nan)) == 0.0
            and float(metadata.get("diskPlungeFloor", math.nan)) == 0.0
            and metadata.get("visibleMode") is False,
        "observer_and_background_extras_disabled":
            int(metadata.get("motionBlurSamples", 0)) == 1
            and metadata.get("rayBundleSSAA") is False
            and metadata.get("rayBundleJacobian") is False
            and metadata.get("observerWorldlineEnabled") is False
            and metadata.get("backgroundMode") == "off",
        "raw_scientific_interpretation_exact":
            metadata.get("realismProfile") == "physical"
            and metadata.get("presentationMode") == "scientific"
            and metadata.get("look") == "linear",
        "collision_contract_exact":
            metadata.get("collisionStride") == 64
            and metadata.get("spectralEncoding") == "gfactor_v1"
            and metadata.get("gFactorEncoding")
            == "unclamped_invariant_eobs_over_eemit_v1"
            and metadata.get("collisionTemperatureEncoding")
            == "authoritative_Teff_K_before_fcol_v1"
            and metadata.get("collisionTemperatureModel")
            == "page_thorne_teff_mdot_edd_outer_taper_v1"
            and metadata.get("emissionAngleEncoding")
            == "direct_world.w=-(1+mu_emit),v1"
            and metadata.get("thinSurfaceGeometry")
            == "equatorial_zero_thickness_v1",
        "safe_precise_loaded_product":
            metadata.get("metalMathMode") == "safe-precise"
            and metadata.get("metalLibraryLoadPolicy") == "executable-adjacent-v1"
            and metadata.get("metalLibrarySHA256")
            == product["metallibSHA256"]
            and metadata.get("rendererSourceAggregateSHA256")
            == product["source"]["aggregateSHA256"]
            and metadata.get("rendererSourceFileCount")
            == product["source"]["fileCount"],
    }


def run_production_scene(
    *,
    binary: Path,
    product: Mapping[str, Any],
    out_dir: Path,
    scene: Mapping[str, Any],
    timeout_s: float,
    quiet: bool,
) -> dict[str, Any]:
    scene_id = str(scene["id"])
    runs_dir = out_dir / "runs"
    if not os.path.lexists(runs_dir):
        create_private_subdirectory(out_dir, "runs")
    else:
        _validate_private_directory(runs_dir)
    attempt_nonce = secrets.token_hex(16)
    scene_dir = create_private_subdirectory(
        runs_dir, f"{scene_id}--{attempt_nonce}"
    )
    scene_identity = _validate_private_directory(scene_dir)
    collision_path = scene_dir / "collisions.bin"
    image_path = scene_dir / "preview.png"
    metadata_path = Path(str(collision_path) + ".json")
    for artifact in (collision_path, metadata_path, image_path):
        if os.path.lexists(artifact):
            raise PreparationError(
                f"fresh renderer scene unexpectedly contains {artifact.name}"
            )
    command = render_command(
        binary,
        collision_path,
        image_path,
        width=int(scene["width"]),
        height=int(scene["height"]),
        step_m=float(scene["h"]),
    )
    if not quiet:
        print(
            f"[production] {scene_id}: {scene['width']}x{scene['height']} "
            f"h={scene['h']}",
            flush=True,
        )
    started = time.monotonic()
    started_wall_ns = time.time_ns()
    renderer_env = dict(os.environ)
    renderer_env.pop("BH_METALLIB_PATH", None)
    try:
        completed = subprocess.run(
            command,
            cwd=str(ROOT),
            env=renderer_env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired as error:
        raise PreparationError(
            f"renderer scene {scene_id} timed out after {timeout_s}s"
        ) from error
    log_path = scene_dir / "renderer.log"
    log_path.write_text(
        completed.stdout + "\n--- stderr ---\n" + completed.stderr,
        encoding="utf-8",
    )
    if completed.returncode != 0:
        raise PreparationError(
            f"renderer scene {scene_id} failed ({completed.returncode}); "
            f"see {log_path}"
        )
    scene_after = _validate_private_directory(scene_dir)
    if (
        scene_identity.st_dev,
        scene_identity.st_ino,
    ) != (
        scene_after.st_dev,
        scene_after.st_ino,
    ):
        raise PreparationError(f"renderer scene directory changed: {scene_dir}")
    artifact_stats: dict[str, os.stat_result] = {}
    for role, artifact in (
        ("collision64", collision_path),
        ("metadata", metadata_path),
        ("preview", image_path),
    ):
        try:
            info = os.lstat(artifact)
        except FileNotFoundError as error:
            raise PreparationError(
                f"renderer scene {scene_id} did not create fresh {role}"
            ) from error
        if (
            stat.S_ISLNK(info.st_mode)
            or not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_nlink != 1
            or info.st_dev != scene_identity.st_dev
            or info.st_size <= 0
            or max(info.st_mtime_ns, info.st_ctime_ns) < started_wall_ns
        ):
            raise PreparationError(
                f"renderer scene {scene_id} produced invalid/stale {role}"
            )
        artifact_stats[role] = info
    if not collision_path.is_file() or not metadata_path.is_file():
        raise PreparationError(
            f"renderer scene {scene_id} did not preserve collision64 + metadata"
        )
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    records = np.fromfile(collision_path, dtype=COLLISION_DTYPE)
    expected_count = int(scene["width"]) * int(scene["height"])
    if records.size != expected_count:
        raise PreparationError(
            f"{scene_id}: {records.size} collision records != {expected_count}"
        )
    hit = records["hit"] == 1
    terminal = records["terminal_status"].astype(np.int64)
    g_factor = records["v_disk"][:, 0].astype(np.float64)
    mu_emit = -records["direct_world"][:, 3].astype(np.float64) - 1.0
    # CollisionInfo stores the source radius in Schwarzschild radii; Gyoto and
    # SIM5 use r/M, hence the exact factor of two.
    radius_m = 2.0 * records["emit_r_norm"].astype(np.float64)
    radius_crosscheck_m = (
        records["v_disk"][:, 1].astype(np.float64)
        / float(metadata["observerRgMeters"])
    )
    temperature = records["temperature"].astype(np.float64)
    metadata_gates = metadata_contract(
        metadata,
        width=int(scene["width"]),
        height=int(scene["height"]),
        step_m=float(scene["h"]),
        product=product,
    )
    statuses, counts = np.unique(terminal, return_counts=True)
    terminal_counts = {
        str(int(status)): int(count) for status, count in zip(statuses, counts)
    }
    data_gates = {
        "metadata_contract_exact": all(metadata_gates.values()),
        "hit_flags_binary": bool(np.all(np.isin(records["hit"], (0, 1)))),
        "physical_terminals_only": set(int(value) for value in statuses)
        .issubset({1, 2, 3}),
        "hit_terminal_consistent": bool(
            np.all(terminal[hit] == 1) and np.all(terminal[~hit] != 1)
        ),
        "expected_terminal_population":
            (
                bool(np.all(terminal == int(scene["expectedTerminal"])))
                and not np.any(hit)
                if "expectedTerminal" in scene
                else 0 < int(np.count_nonzero(hit)) < records.size
            ),
        "hit_fields_finite_physical": bool(
            np.all(np.isfinite(radius_m[hit]))
            and np.all((radius_m[hit] > R_IN_M) & (radius_m[hit] < R_OUT_M))
            and np.all(np.isfinite(g_factor[hit]))
            and np.all(g_factor[hit] > 0.0)
            and np.all(np.isfinite(mu_emit[hit]))
            and np.all((mu_emit[hit] >= 0.0) & (mu_emit[hit] <= 1.0))
            and np.all(np.isfinite(temperature[hit]))
            and np.all(temperature[hit] > 0.0)
        ),
        "radius_dual_encoding_consistent": bool(
            not np.any(hit)
            or np.max(np.abs(radius_m[hit] - radius_crosscheck_m[hit]))
            <= 3.0e-3
        ),
    }
    if not all(data_gates.values()):
        raise PreparationError(
            f"renderer scene {scene_id} collision contract failed: {data_gates}"
        )
    return {
        "id": scene_id,
        "sceneDirectory": str(scene_dir),
        "attemptNonce": attempt_nonce,
        "freshExclusiveSceneDirectory": True,
        "rendererRunNonceEchoedInMetadata": False,
        "width": int(scene["width"]),
        "height": int(scene["height"]),
        "hM": float(scene["h"]),
        "command": command,
        "elapsedSeconds": time.monotonic() - started,
        "collision64": str(collision_path),
        "collision64Bytes": artifact_stats["collision64"].st_size,
        "collision64SHA256": sha256_file(collision_path),
        "metadata": str(metadata_path),
        "metadataSHA256": sha256_file(metadata_path),
        "preview": str(image_path),
        "previewBytes": artifact_stats["preview"].st_size,
        "previewSHA256": sha256_file(image_path),
        "rendererLog": str(log_path),
        "rendererLogSHA256": sha256_file(log_path),
        "terminalCounts": terminal_counts,
        "hitCount": int(np.count_nonzero(hit)),
        "metadataGates": metadata_gates,
        "gates": data_gates,
        "arrays": {
            "terminal": terminal,
            "hit": hit,
            "radiusM": radius_m,
            "gFactor": g_factor,
            "muEmit": mu_emit,
            "teffK": temperature,
        },
        "metadataPayload": metadata,
        "passed": all(data_gates.values()),
    }


def pixel_center_directions(
    width: int, height: int, fov_deg: float
) -> np.ndarray:
    focal = width / (2.0 * math.tan(0.5 * math.radians(fov_deg)))
    x = np.arange(width, dtype=np.float64) + 0.5 - 0.5 * width
    y = np.arange(height, dtype=np.float64) + 0.5 - 0.5 * height
    xx, yy = np.meshgrid(x, y)
    directions = np.stack(
        (xx, yy, np.full_like(xx, -focal)), axis=-1
    ).reshape(-1, 3)
    directions /= np.linalg.norm(directions, axis=1)[:, None]
    return directions


def run_gyoto_batches(
    binary: Path,
    lines: Sequence[str],
    *,
    max_workers: int,
) -> tuple[str, dict[str, Any]]:
    if not lines:
        return "", {"workerCount": 0, "batchCount": 0, "batchRayCounts": []}
    # Keep at least 64 rays per process so small corpus runs do not pay more
    # dynamic-loader overhead than geodesic work. Contiguous batches plus
    # ordered future collection preserve the canonical raster order exactly.
    worker_count = min(max_workers, max(1, math.ceil(len(lines) / 64)))
    batch_size = math.ceil(len(lines) / worker_count)
    batches = [
        list(lines[start : start + batch_size])
        for start in range(0, len(lines), batch_size)
    ]

    def execute(batch: Sequence[str]) -> str:
        input_text = "\n".join(batch) + "\n"
        return run([binary], input_text=input_text).stdout

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=worker_count
    ) as executor:
        futures = [executor.submit(execute, batch) for batch in batches]
        stdout_parts = [future.result() for future in futures]
    return "".join(stdout_parts), {
        "workerCount": worker_count,
        "batchCount": len(batches),
        "batchRayCounts": [len(batch) for batch in batches],
        "ordering": "contiguous-input-batches-concatenated-in-submit-order",
    }


def run_external_scene(
    *,
    gyoto_binary: Path,
    sim5_binary: Path,
    production: Mapping[str, Any],
    out_dir: Path,
    gyoto_workers: int,
    quiet: bool,
) -> dict[str, Any]:
    scene_id = str(production["id"])
    width = int(production["width"])
    height = int(production["height"])
    step_m = float(production["hM"])
    metadata = production["metadataPayload"]
    event = metadata["observerEventBL"]
    roll = float(metadata["roll"])
    directions = pixel_center_directions(width, height, float(metadata["fov"]))
    gyoto_lines: list[str] = []
    for index, direction in enumerate(directions):
        gyoto_lines.append(
            " ".join(
                [
                    f"{scene_id}_p{index}",
                    f"{float(event[1]):.17g}",
                    f"{float(event[2]):.17g}",
                    f"{float(event[3]):.17g}",
                    f"{roll:.17g}",
                    f"{R_IN_M:.17g}",
                    f"{R_OUT_M:.17g}",
                    f"{GYOTO_ESCAPE_R_M:.17g}",
                    f"{GYOTO_CAPTURE_CERTIFICATE_R_M:.17g}",
                    f"{GYOTO_T_LIMIT_M:.17g}",
                    f"{step_m:.17g}",
                    *(f"{float(value):.17g}" for value in direction),
                ]
            )
        )
    gyoto_input = "\n".join(gyoto_lines) + "\n"
    scene_dir = Path(str(production["sceneDirectory"]))
    _validate_private_directory(scene_dir)
    gyoto_input_path = scene_dir / "gyoto_input.txt"
    gyoto_stdout_path = scene_dir / "gyoto_stdout.txt"
    gyoto_input_path.write_text(gyoto_input, encoding="ascii")
    if not quiet:
        print(
            f"[Gyoto] {scene_id}: {width * height} rays, step={step_m}",
            flush=True,
        )
    started = time.monotonic()
    gyoto_stdout, batch_report = run_gyoto_batches(
        gyoto_binary, gyoto_lines, max_workers=gyoto_workers
    )
    gyoto_stdout_path.write_text(gyoto_stdout, encoding="utf-8")
    rows = parse_gyoto_rows(gyoto_stdout)
    if len(rows) != width * height:
        raise PreparationError(
            f"Gyoto {scene_id}: {len(rows)} rows != {width * height}"
        )
    expected_ids = [f"{scene_id}_p{index}" for index in range(width * height)]
    if [row["id"] for row in rows] != expected_ids:
        raise PreparationError(f"Gyoto {scene_id} reordered or omitted rays")
    status = np.asarray([row["status"] for row in rows], dtype=np.int64)
    radius_m = np.asarray(
        [row["eventRadiusM"] for row in rows], dtype=np.float64
    )
    g_factor = np.asarray(
        [row["gFactor"] for row in rows], dtype=np.float64
    )
    mu_emit = np.asarray(
        [row["muEmit"] for row in rows], dtype=np.float64
    )
    hit = status == 1
    event_null = np.asarray(
        [row["eventNull"] for row in rows], dtype=np.float64
    )
    initial_null = np.asarray(
        [row["initialNull"] for row in rows], dtype=np.float64
    )
    energy_drift = np.asarray(
        [
            relative_drift(row["initialEnergy"], row["eventEnergy"])
            for row in rows
        ],
        dtype=np.float64,
    )
    angular_drift = np.asarray(
        [
            relative_drift(
                row["initialAngularMomentum"], row["eventAngularMomentum"]
            )
            for row in rows
        ],
        dtype=np.float64,
    )
    external_gates = {
        "physical_terminals_only": set(int(value) for value in status)
        .issubset({1, 2, 3}),
        "unresolved_terminal_absent": not np.any(np.isin(status, (4, 5))),
        "hit_fields_finite_physical": bool(
            np.all(np.isfinite(radius_m[hit]))
            and np.all((radius_m[hit] > R_IN_M) & (radius_m[hit] < R_OUT_M))
            and np.all(np.isfinite(g_factor[hit]))
            and np.all(g_factor[hit] > 0.0)
            and np.all(np.isfinite(mu_emit[hit]))
            and np.all((mu_emit[hit] >= 0.0) & (mu_emit[hit] <= 1.0))
        ),
        "initial_null_bounded":
            float(np.max(np.abs(initial_null))) <= 2.0e-12,
        "event_null_bounded":
            float(np.max(np.abs(event_null))) <= 2.0e-6,
        "energy_drift_bounded": float(np.max(energy_drift)) <= 2.0e-6,
        "angular_momentum_drift_bounded":
            float(np.max(angular_drift)) <= 2.0e-6,
    }
    if not all(external_gates.values()):
        raise PreparationError(
            f"Gyoto {scene_id} invariant/terminal gate failed: {external_gates}"
        )

    mass_solar = MASS_KG / SOLAR_MASS_KG
    mdot_sim5 = sim5_mdot_parameter(
        MASS_KG, MDOT_EDD, RADIATIVE_EFFICIENCY
    )
    hit_indices = np.flatnonzero(hit)
    sim5_lines = [
        (
            f"{mass_solar:.17g} {mdot_sim5:.17g} 0 "
            f"{R_IN_M:.17g} {radius_m[index]:.17g}"
        )
        for index in hit_indices
    ]
    sim5_input = "\n".join(sim5_lines) + "\n"
    sim5_input_path = scene_dir / "sim5_input.txt"
    sim5_stdout_path = scene_dir / "sim5_stdout.txt"
    sim5_input_path.write_text(sim5_input, encoding="ascii")
    if not quiet:
        print(f"[SIM5] {scene_id}: {hit_indices.size} radii", flush=True)
    sim5_completed = run([sim5_binary], input_text=sim5_input)
    sim5_stdout_path.write_text(sim5_completed.stdout, encoding="utf-8")
    sim5_rows = parse_sim5_rows(sim5_completed.stdout)
    if len(sim5_rows) != hit_indices.size:
        raise PreparationError(
            f"SIM5 {scene_id}: {len(sim5_rows)} rows != {hit_indices.size}"
        )
    expected_state = {
        "storedMassSolar": float(np.float32(mass_solar)),
        "storedMdotEdd": float(np.float32(mdot_sim5)),
        "storedSpin": float(np.float32(0.0)),
        "storedInnerRadiusM": float(np.float32(R_IN_M)),
    }
    if any(
        row[key] != expected
        for row in sim5_rows
        for key, expected in expected_state.items()
    ):
        raise PreparationError(f"SIM5 {scene_id} retained unexpected source state")
    teff = np.zeros(width * height, dtype=np.float64)
    flux_si = np.asarray(
        [
            row["fluxErgCmMinus2SMinus1"] * SIM5_CGS_TO_SI_FLUX
            for row in sim5_rows
        ],
        dtype=np.float64,
    )
    taper = outer_taper(radius_m[hit], R_IN_M, R_OUT_M)
    tapered_flux = flux_si * taper
    if np.any(~np.isfinite(tapered_flux)) or np.any(tapered_flux <= 0.0):
        raise PreparationError(
            f"SIM5 {scene_id} returned invalid tapered one-face flux"
        )
    teff[hit] = (tapered_flux / SIGMA_SB) ** 0.25
    statuses, counts = np.unique(status, return_counts=True)
    return {
        "id": scene_id,
        "width": width,
        "height": height,
        "stepM": step_m,
        "elapsedSeconds": time.monotonic() - started,
        "gyoto": {
            "input": str(gyoto_input_path),
            "inputSHA256": sha256_file(gyoto_input_path),
            "stdout": str(gyoto_stdout_path),
            "stdoutSHA256": sha256_file(gyoto_stdout_path),
            "terminalCounts": {
                str(int(key)): int(value)
                for key, value in zip(statuses, counts)
            },
            "maxAbsInitialNull": float(np.max(np.abs(initial_null))),
            "maxAbsEventNull": float(np.max(np.abs(event_null))),
            "maxRelativeEnergyDrift": float(np.max(energy_drift)),
            "maxRelativeAngularMomentumDrift":
                float(np.max(angular_drift)),
            "parallelExecution": batch_report,
            "gates": external_gates,
        },
        "sim5": {
            "input": str(sim5_input_path),
            "inputSHA256": sha256_file(sim5_input_path),
            "stdout": str(sim5_stdout_path),
            "stdoutSHA256": sha256_file(sim5_stdout_path),
            "radiusEvaluationCount": int(hit_indices.size),
            "radiusInterpolationUsed": False,
            "storedBinary32State": expected_state,
            "physicalMdotKgPerS": production_mdot_kg_s(
                MASS_KG, MDOT_EDD, RADIATIVE_EFFICIENCY
            ),
            "sim5MdotParameter": mdot_sim5,
        },
        "arrays": {
            "terminal": status,
            "hit": hit,
            "radiusM": radius_m,
            "gFactor": g_factor,
            "muEmit": mu_emit,
            "teffK": teff,
        },
        "passed": all(external_gates.values()),
    }


def planck_mixture_observables(
    temperature_k: np.ndarray,
    angular_weight_sr: np.ndarray,
    energy_edges_kev: np.ndarray,
    order: int,
) -> dict[str, Any]:
    if order not in {4, 8}:
        raise ValueError("only frozen spectral orders 4 and 8 are accepted")
    temperature = np.asarray(temperature_k, dtype=np.float64).reshape(-1)
    angular = np.asarray(angular_weight_sr, dtype=np.float64).reshape(-1)
    edges = np.asarray(energy_edges_kev, dtype=np.float64)
    if (
        temperature.size == 0
        or temperature.size != angular.size
        or np.any(~np.isfinite(temperature))
        or np.any(temperature <= 0.0)
        or np.any(~np.isfinite(angular))
        or np.any(angular < 0.0)
        or edges.ndim != 1
        or edges.size < 3
        or np.any(~np.isfinite(edges))
        or np.any(edges <= 0.0)
        or np.any(np.diff(edges) <= 0.0)
    ):
        raise PreparationError("invalid absolute spectrum integration inputs")
    midpoint = 0.5 * (edges[:-1] + edges[1:])
    half_width = 0.5 * (edges[1:] - edges[:-1])
    width = edges[1:] - edges[:-1]
    nodes, weights = np.polynomial.legendre.leggauss(order)
    photon_average = np.zeros(midpoint.size, dtype=np.float64)
    photon_integral = np.zeros(midpoint.size, dtype=np.float64)
    energy_integral = np.zeros(midpoint.size, dtype=np.float64)
    for node, weight in zip(nodes, weights):
        energy_kev = midpoint + node * half_width
        intensity = photon_planck_per_kev(energy_kev, temperature)
        pixel_flux = np.sum(intensity * angular[:, None], axis=0)
        photon_average += 0.5 * weight * pixel_flux
        photon_integral += weight * half_width * pixel_flux
        energy_integral += (
            weight * half_width * pixel_flux * energy_kev * KEV_J
        )
    if not np.allclose(
        photon_average * width,
        photon_integral,
        rtol=2.0e-15,
        atol=0.0,
    ):
        raise PreparationError("photon bin-average/integral identity failed")
    return {
        "order": order,
        "energyEdgesKeV": edges.tolist(),
        "photonFluxPerM2SKeV": photon_average.tolist(),
        "integratedPhotonFluxPerM2S": float(np.sum(photon_integral)),
        "integratedEnergyFluxWPerM2": float(np.sum(energy_integral)),
    }


def radiometry_for_arrays(
    arrays: Mapping[str, np.ndarray],
    *,
    width: int,
    height: int,
    order: int,
) -> dict[str, Any]:
    hit = arrays["hit"]
    g_factor = arrays["gFactor"][hit]
    mu_emit = arrays["muEmit"][hit]
    teff = arrays["teffK"][hit]
    omega = pixel_solid_angles(width, height, FOV_DEG).reshape(-1)[hit]
    angular_weight = (
        omega * F_COL**-4 * (0.5 + 0.75 * mu_emit)
    )
    temperature_observed = g_factor * F_COL * teff
    result = planck_mixture_observables(
        temperature_observed,
        angular_weight,
        ENERGY_EDGES_KEV,
        order,
    )
    bolometric_pixel = np.zeros(width * height, dtype=np.float64)
    bolometric_pixel[hit] = (
        omega
        * (0.5 + 0.75 * mu_emit)
        * g_factor**4
        * SIGMA_SB
        * teff**4
        / math.pi
    )
    result.update(
        {
            "normalizationFitted": False,
            "pixelSolidAngleSumSr": float(
                np.sum(pixel_solid_angles(width, height, FOV_DEG))
            ),
            "bolometricPixelFluxWPerM2": bolometric_pixel,
            "bolometricFluxWPerM2": float(np.sum(bolometric_pixel)),
        }
    )
    return result


def scalar_relative(left: float, right: float) -> float:
    return abs(left - right) / max(abs(right), 1.0e-300)


def spectrum_score(
    production: Mapping[str, Any],
    external: Mapping[str, Any],
    thresholds: Mapping[str, Any],
) -> dict[str, Any]:
    p = np.asarray(production["photonFluxPerM2SKeV"], dtype=np.float64)
    e = np.asarray(external["photonFluxPerM2SKeV"], dtype=np.float64)
    if p.shape != e.shape or p.size == 0 or np.any(e < 0.0):
        raise PreparationError("fine spectra have incompatible shapes/values")
    peak = float(np.max(e))
    if not peak > 0.0:
        raise PreparationError("external fine spectrum has no signal")
    floor = float(thresholds["significantBinFloorOfPeak"])
    significant = e >= floor * peak
    relative = np.abs(p[significant] - e[significant]) / e[significant]
    photon_relative = scalar_relative(
        float(production["integratedPhotonFluxPerM2S"]),
        float(external["integratedPhotonFluxPerM2S"]),
    )
    energy_relative = scalar_relative(
        float(production["integratedEnergyFluxWPerM2"]),
        float(external["integratedEnergyFluxWPerM2"]),
    )
    max_relative = float(np.max(relative))
    gates = {
        "significant_bin_max_relative":
            max_relative <= float(thresholds["fineSpectrumMaxRelative"]),
        "integrated_photon_flux_relative":
            photon_relative
            <= float(thresholds["fineIntegratedPhotonFluxRelative"]),
        "integrated_energy_flux_relative":
            energy_relative
            <= float(thresholds["fineIntegratedEnergyFluxRelative"]),
    }
    return {
        "maxSignificantBinRelative": max_relative,
        "significantBinCount": int(np.count_nonzero(significant)),
        "significantBinFloorOfPeak": floor,
        "integratedPhotonFluxRelative": photon_relative,
        "integratedEnergyFluxRelative": energy_relative,
        "thresholds": {
            "maxSignificantBinRelative":
                float(thresholds["fineSpectrumMaxRelative"]),
            "integratedPhotonFluxRelative":
                float(thresholds["fineIntegratedPhotonFluxRelative"]),
            "integratedEnergyFluxRelative":
                float(thresholds["fineIntegratedEnergyFluxRelative"]),
        },
        "gates": gates,
        "passed": all(gates.values()),
    }


def direct_fine_score(
    production: Mapping[str, np.ndarray],
    external: Mapping[str, np.ndarray],
    thresholds: Mapping[str, Any],
) -> dict[str, Any]:
    p_terminal = production["terminal"]
    e_terminal = external["terminal"]
    p_hit = production["hit"]
    e_hit = external["hit"]
    common = p_hit & e_hit
    if not np.any(common):
        raise PreparationError("fine comparison has no common disk hits")
    terminal_mismatch = int(np.count_nonzero(p_terminal != e_terminal))
    hit_mismatch = int(np.count_nonzero(p_hit != e_hit))
    radius_abs = np.abs(
        production["radiusM"][common] - external["radiusM"][common]
    )
    g_relative = np.abs(
        production["gFactor"][common] - external["gFactor"][common]
    ) / external["gFactor"][common]
    mu_abs = np.abs(
        production["muEmit"][common] - external["muEmit"][common]
    )
    teff_relative = np.abs(
        production["teffK"][common] - external["teffK"][common]
    ) / external["teffK"][common]
    gates = {
        "terminal_mismatch_count":
            terminal_mismatch <= int(thresholds["terminalMismatchCount"]),
        "hit_mask_mismatch_count":
            hit_mismatch <= int(thresholds["hitMaskMismatchCount"]),
        "hit_radius_max_abs_m":
            float(np.max(radius_abs))
            <= float(thresholds["hitRadiusMaxAbsM"]),
        "g_factor_max_relative":
            float(np.max(g_relative))
            <= float(thresholds["gFactorMaxRelative"]),
        "mu_emit_max_abs":
            float(np.max(mu_abs))
            <= float(thresholds["muEmitMaxAbs"]),
    }
    return {
        "terminalMismatchCount": terminal_mismatch,
        "hitMaskMismatchCount": hit_mismatch,
        "commonHitCount": int(np.count_nonzero(common)),
        "hitRadiusMaxAbsM": float(np.max(radius_abs)),
        "gFactorMaxRelative": float(np.max(g_relative)),
        "muEmitMaxAbs": float(np.max(mu_abs)),
        "teffMaxRelativeDiagnostic": float(np.max(teff_relative)),
        "teffMedianRelativeDiagnostic": float(np.median(teff_relative)),
        "teffScored": False,
        "thresholds": {
            key: thresholds[key]
            for key in (
                "terminalMismatchCount",
                "hitMaskMismatchCount",
                "hitRadiusMaxAbsM",
                "gFactorMaxRelative",
                "muEmitMaxAbs",
            )
        },
        "gates": gates,
        "passed": all(gates.values()),
    }


def quadrature_score(
    order4: Mapping[str, Any],
    order8: Mapping[str, Any],
    threshold: float,
    significant_floor: float,
) -> dict[str, Any]:
    four = np.asarray(order4["photonFluxPerM2SKeV"], dtype=np.float64)
    eight = np.asarray(order8["photonFluxPerM2SKeV"], dtype=np.float64)
    significant = eight >= significant_floor * float(np.max(eight))
    bin_relative = np.abs(four[significant] - eight[significant]) / eight[
        significant
    ]
    photon_relative = scalar_relative(
        float(order4["integratedPhotonFluxPerM2S"]),
        float(order8["integratedPhotonFluxPerM2S"]),
    )
    energy_relative = scalar_relative(
        float(order4["integratedEnergyFluxWPerM2"]),
        float(order8["integratedEnergyFluxWPerM2"]),
    )
    maximum = max(
        float(np.max(bin_relative)), photon_relative, energy_relative
    )
    return {
        "maxSignificantBinRelative": float(np.max(bin_relative)),
        "integratedPhotonFluxRelative": photon_relative,
        "integratedEnergyFluxRelative": energy_relative,
        "maximumScoredRelative": maximum,
        "threshold": threshold,
        "passed": maximum <= threshold,
    }


def ladder_score(
    ids: Sequence[str],
    radiometry: Mapping[str, Mapping[str, Any]],
    threshold: float,
) -> dict[str, Any]:
    rows = [radiometry[run_id] for run_id in ids]

    def delta(left: Mapping[str, Any], right: Mapping[str, Any]) -> dict[str, float]:
        photon = scalar_relative(
            float(left["integratedPhotonFluxPerM2S"]),
            float(right["integratedPhotonFluxPerM2S"]),
        )
        energy = scalar_relative(
            float(left["integratedEnergyFluxWPerM2"]),
            float(right["integratedEnergyFluxWPerM2"]),
        )
        return {
            "integratedPhotonFluxRelative": photon,
            "integratedEnergyFluxRelative": energy,
            "maximumRelative": max(photon, energy),
        }

    coarse_medium = delta(rows[0], rows[1])
    medium_fine = delta(rows[1], rows[2])
    return {
        "runIDs": list(ids),
        "coarseToMedium": coarse_medium,
        "mediumToFine": medium_fine,
        "fineChangeThreshold": threshold,
        "monotoneDiagnostic":
            medium_fine["maximumRelative"]
            <= coarse_medium["maximumRelative"] + 1.0e-15,
        "passed": medium_fine["maximumRelative"] <= threshold,
    }


def public_radiometry(value: Mapping[str, Any]) -> dict[str, Any]:
    return {
        key: item
        for key, item in value.items()
        if key != "bolometricPixelFluxWPerM2"
    }


def public_production_scene(value: Mapping[str, Any]) -> dict[str, Any]:
    return {
        key: item
        for key, item in value.items()
        if key not in {"arrays", "metadataPayload"}
    }


def public_external_scene(value: Mapping[str, Any]) -> dict[str, Any]:
    return {key: item for key, item in value.items() if key != "arrays"}


def full_comparison(
    args: argparse.Namespace,
    out_dir: Path,
    contract: Mapping[str, Any],
) -> dict[str, Any]:
    product_before = renderer_product_state(
        args.binary,
        expected_binary_sha256=args.expected_binary_sha256,
        expected_metallib_sha256=args.expected_metallib_sha256,
        expected_manifest_sha256=args.expected_pair_manifest_sha256,
    )
    initial_snapshot = renderer_snapshot(product_before)
    prepared = preparation(args, out_dir)
    gyoto_binary = Path(prepared["gyotoHarness"]["binary"])
    sim5_binary = Path(prepared["sim5Harness"]["binary"])
    production: dict[str, Any] = {}
    external: dict[str, Any] = {}
    production_radiometry: dict[str, Any] = {}
    external_radiometry: dict[str, Any] = {}
    production_order8: dict[str, Any] = {}
    external_order8: dict[str, Any] = {}
    for scene in FULL_RUNS:
        run_id = str(scene["id"])
        production[run_id] = run_production_scene(
            binary=Path(product_before["binary"]),
            product=product_before,
            out_dir=out_dir,
            scene=scene,
            timeout_s=args.render_timeout,
            quiet=args.quiet,
        )
        external[run_id] = run_external_scene(
            gyoto_binary=gyoto_binary,
            sim5_binary=sim5_binary,
            production=production[run_id],
            out_dir=out_dir,
            gyoto_workers=args.gyoto_workers,
            quiet=args.quiet,
        )
        production_radiometry[run_id] = radiometry_for_arrays(
            production[run_id]["arrays"],
            width=int(scene["width"]),
            height=int(scene["height"]),
            order=4,
        )
        external_radiometry[run_id] = radiometry_for_arrays(
            external[run_id]["arrays"],
            width=int(scene["width"]),
            height=int(scene["height"]),
            order=4,
        )
    capture_id = str(CAPTURE_PROBE["id"])
    production[capture_id] = run_production_scene(
        binary=Path(product_before["binary"]),
        product=product_before,
        out_dir=out_dir,
        scene=CAPTURE_PROBE,
        timeout_s=args.render_timeout,
        quiet=args.quiet,
    )
    external[capture_id] = run_external_scene(
        gyoto_binary=gyoto_binary,
        sim5_binary=sim5_binary,
        production=production[capture_id],
        out_dir=out_dir,
        gyoto_workers=args.gyoto_workers,
        quiet=args.quiet,
    )
    capture_production_terminal = production[capture_id]["arrays"]["terminal"]
    capture_external_terminal = external[capture_id]["arrays"]["terminal"]
    capture_probe = {
        "certificateRadiusM": GYOTO_CAPTURE_CERTIFICATE_R_M,
        "notAHorizonEvent": True,
        "expectedTerminal": int(CAPTURE_PROBE["expectedTerminal"]),
        "productionTerminal": int(capture_production_terminal[0]),
        "externalTerminal": int(capture_external_terminal[0]),
        "productionHit": bool(production[capture_id]["arrays"]["hit"][0]),
        "externalHit": bool(external[capture_id]["arrays"]["hit"][0]),
    }
    capture_probe["passed"] = (
        capture_probe["productionTerminal"] == capture_probe["expectedTerminal"]
        and capture_probe["externalTerminal"] == capture_probe["expectedTerminal"]
        and capture_probe["productionHit"] is False
        and capture_probe["externalHit"] is False
    )
    guard_scene_id = str(HIGH_RESOLUTION_VALIDITY_GUARD["id"])
    try:
        guard_run = run_production_scene(
            binary=Path(product_before["binary"]),
            product=product_before,
            out_dir=out_dir,
            scene=HIGH_RESOLUTION_VALIDITY_GUARD,
            timeout_s=args.render_timeout,
            quiet=args.quiet,
        )
        high_resolution_guard: dict[str, Any] = {
            "executed": True,
            "passed": True,
            "run": public_production_scene(guard_run),
        }
    except Exception as error:
        guard_logs = sorted(
            (out_dir / "runs").glob(f"{guard_scene_id}--*/renderer.log")
        )
        guard_log = guard_logs[-1] if len(guard_logs) == 1 else None
        high_resolution_guard = {
            "executed": True,
            "passed": False,
            "expected": (
                "all 384x256 production rays terminate as disk hit, "
                "inward capture certificate, or outer escape"
            ),
            "failure": {
                "type": type(error).__name__,
                "message": str(error),
            },
            "rendererLog": str(guard_log) if guard_log is not None else None,
            "rendererLogSHA256":
                sha256_file(guard_log) if guard_log is not None else None,
        }
    fixture_id = "pixel_fine"
    fine_id = "pixel_convergence_fine"
    production_order8[fine_id] = radiometry_for_arrays(
        production[fine_id]["arrays"],
        width=int(production[fine_id]["width"]),
        height=int(production[fine_id]["height"]),
        order=8,
    )
    external_order8[fine_id] = radiometry_for_arrays(
        external[fine_id]["arrays"],
        width=int(external[fine_id]["width"]),
        height=int(external[fine_id]["height"]),
        order=8,
    )
    thresholds = contract["hardThresholds"]
    fixture_direct = direct_fine_score(
        production[fixture_id]["arrays"],
        external[fixture_id]["arrays"],
        thresholds,
    )
    fixture_spectrum = spectrum_score(
        production_radiometry[fixture_id],
        external_radiometry[fixture_id],
        thresholds,
    )
    direct = direct_fine_score(
        production[fine_id]["arrays"],
        external[fine_id]["arrays"],
        thresholds,
    )
    spectrum = spectrum_score(
        production_radiometry[fine_id],
        external_radiometry[fine_id],
        thresholds,
    )
    production_integrator = ladder_score(
        INTEGRATOR_LADDER,
        production_radiometry,
        float(thresholds["productionIntegratorFineChangeRelative"]),
    )
    external_integrator = ladder_score(
        INTEGRATOR_LADDER,
        external_radiometry,
        float(thresholds["externalIntegratorFineChangeRelative"]),
    )
    production_pixel = ladder_score(
        PIXEL_LADDER,
        production_radiometry,
        float(thresholds["productionPixelFineChangeRelative"]),
    )
    external_pixel = ladder_score(
        PIXEL_LADDER,
        external_radiometry,
        float(thresholds["externalPixelFineChangeRelative"]),
    )
    production_quadrature = quadrature_score(
        production_radiometry[fine_id],
        production_order8[fine_id],
        float(thresholds["spectralOrder4To8Relative"]),
        float(thresholds["significantBinFloorOfPeak"]),
    )
    external_quadrature = quadrature_score(
        external_radiometry[fine_id],
        external_order8[fine_id],
        float(thresholds["spectralOrder4To8Relative"]),
        float(thresholds["significantBinFloorOfPeak"]),
    )
    production_bolometric = production_radiometry[fine_id][
        "bolometricPixelFluxWPerM2"
    ]
    external_bolometric = external_radiometry[fine_id][
        "bolometricPixelFluxWPerM2"
    ]
    bolometric_nonzero = external_bolometric > 0.0
    bolometric_diagnostic = {
        "integratedRelative": scalar_relative(
            float(np.sum(production_bolometric)),
            float(np.sum(external_bolometric)),
        ),
        "maxNonzeroPixelRelative": float(
            np.max(
                np.abs(
                    production_bolometric[bolometric_nonzero]
                    - external_bolometric[bolometric_nonzero]
                )
                / external_bolometric[bolometric_nonzero]
            )
        ),
        "scored": False,
        "reason":
            "the frozen hard gates score transfer observables and the "
            "predeclared spectrum; this map is a no-fit diagnostic",
    }
    # Preserve completed ray/spectrum evidence if the workspace changes while a
    # long external corpus is running.  Such a change must still fail closed:
    # the frozen binary/metallib/manifest files are hashed independently below,
    # and source-current revalidation becomes an explicit failed gate.
    try:
        product_after = renderer_product_state(
            args.binary,
            expected_binary_sha256=args.expected_binary_sha256,
            expected_metallib_sha256=args.expected_metallib_sha256,
            expected_manifest_sha256=args.expected_pair_manifest_sha256,
        )
        product_after_revalidated = True
        product_after_failure: dict[str, str] | None = None
        final_source = product_after["source"]
    except Exception as error:
        product_after_revalidated = False
        product_after_failure = {
            "type": type(error).__name__,
            "message": str(error),
        }
        final_source = renderer_source_ledger()
        product_after = {
            "validationPassed": False,
            "failure": product_after_failure,
            "source": final_source,
        }
    final_snapshot = renderer_snapshot(product_before)
    source_stable = (
        product_before["source"]["aggregateSHA256"]
        == final_source["aggregateSHA256"]
        and product_before["source"]["files"] == final_source["files"]
    )
    product_stable = initial_snapshot == final_snapshot
    gates = {
        "production_runs_passed":
            all(run["passed"] for run in production.values()),
        "external_runs_passed":
            all(run["passed"] for run in external.values()),
        "fixed_24x16_direct_fixture_passed":
            fixture_direct["passed"] and fixture_spectrum["passed"],
        "fine_terminal_radius_g_mu_passed": direct["passed"],
        "fine_absolute_spectrum_passed": spectrum["passed"],
        "targeted_capture_certificate_probe_passed": capture_probe["passed"],
        "production_384x256_validity_guard_passed":
            high_resolution_guard["passed"],
        "production_integrator_ladder_passed": production_integrator["passed"],
        "external_integrator_ladder_passed": external_integrator["passed"],
        "production_pixel_ladder_passed": production_pixel["passed"],
        "external_pixel_ladder_passed": external_pixel["passed"],
        "production_gl4_gl8_passed": production_quadrature["passed"],
        "external_gl4_gl8_passed": external_quadrature["passed"],
        "renderer_product_stable_during_run": product_stable,
        "renderer_source_aggregate_stable_during_run": source_stable,
        "renderer_product_source_current_revalidated_after_run":
            product_after_revalidated,
    }
    convergence_gates = {
        key: value
        for key, value in gates.items()
        if "ladder" in key
    }
    return {
        "rendererProductBefore": product_before,
        "rendererProductAfter": product_after,
        "rendererProductSnapshotBefore": initial_snapshot,
        "rendererProductSnapshotAfter": final_snapshot,
        "rendererProductAfterValidation": {
            "passed": product_after_revalidated,
            "failure": product_after_failure,
        },
        "externalPreparation": prepared,
        "productionRuns": {
            key: public_production_scene(value)
            for key, value in production.items()
        },
        "externalRuns": {
            key: public_external_scene(value)
            for key, value in external.items()
        },
        "radiometry": {
            "energyEdgesKeV": ENERGY_EDGES_KEV.tolist(),
            "productionOrder4": {
                key: public_radiometry(value)
                for key, value in production_radiometry.items()
            },
            "externalOrder4": {
                key: public_radiometry(value)
                for key, value in external_radiometry.items()
            },
            "productionFineOrder8":
                public_radiometry(production_order8[fine_id]),
            "externalFineOrder8":
                public_radiometry(external_order8[fine_id]),
            "fineBolometricMapDiagnostic": bolometric_diagnostic,
        },
        "fineDirectComparison": direct,
        "fineSpectrumComparison": spectrum,
        "fixed24x16DirectComparison": fixture_direct,
        "fixed24x16SpectrumComparison": fixture_spectrum,
        "targetedCaptureCertificateProbe": capture_probe,
        "productionHighResolutionValidityGuard": high_resolution_guard,
        "ladders": {
            "productionIntegrator": production_integrator,
            "externalIntegrator": external_integrator,
            "productionPixel": production_pixel,
            "externalPixel": external_pixel,
        },
        "quadrature": {
            "productionOrder4To8": production_quadrature,
            "externalOrder4To8": external_quadrature,
        },
        "gates": gates,
        "convergenceGates": convergence_gates,
        "convergencePassed": all(convergence_gates.values()),
        "passed": all(gates.values()),
    }


def load_contract(raw: bytes) -> dict[str, Any]:
    try:
        contract = json.loads(raw)
    except json.JSONDecodeError as error:
        raise PreparationError(f"contract is invalid JSON: {error}") from error
    if not isinstance(contract, dict):
        raise PreparationError("contract root must be an object")
    return contract


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--self-test", action="store_true")
    mode.add_argument("--prepare-only", action="store_true")
    mode.add_argument("--full-compare", action="store_true")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--gyoto-root", type=Path, default=DEFAULT_GYOTO_ROOT)
    parser.add_argument("--gyoto-build", type=Path, default=DEFAULT_GYOTO_BUILD)
    parser.add_argument("--gyoto-prefix", type=Path, default=DEFAULT_GYOTO_PREFIX)
    parser.add_argument("--xerces-prefix", type=Path, default=DEFAULT_XERCES_PREFIX)
    parser.add_argument("--eigen-root", type=Path, default=DEFAULT_EIGEN_ROOT)
    parser.add_argument("--boost-root", type=Path, default=DEFAULT_BOOST_ROOT)
    parser.add_argument("--sim5-root", type=Path, default=DEFAULT_SIM5_ROOT)
    parser.add_argument("--clangxx", default="/usr/bin/clang++")
    parser.add_argument("--clang", default=shutil.which("clang") or "/usr/bin/clang")
    parser.add_argument(
        "--binary",
        type=Path,
        help="source-current safe-precise Release Blackhole executable",
    )
    parser.add_argument("--expected-binary-sha256", default="")
    parser.add_argument("--expected-metallib-sha256", default="")
    parser.add_argument("--expected-pair-manifest-sha256", default="")
    parser.add_argument("--render-timeout", type=float, default=180.0)
    parser.add_argument(
        "--gyoto-workers",
        type=int,
        default=min(8, os.cpu_count() or 1),
        help="independent ordered Gyoto harness processes for full comparison",
    )
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    if args.full_compare:
        required = {
            "--binary": args.binary,
            "--expected-binary-sha256": args.expected_binary_sha256,
            "--expected-metallib-sha256": args.expected_metallib_sha256,
            "--expected-pair-manifest-sha256":
                args.expected_pair_manifest_sha256,
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            parser.error(
                "--full-compare requires explicit frozen product identity: "
                + ", ".join(missing)
            )
        for name in (
            "expected_binary_sha256",
            "expected_metallib_sha256",
            "expected_pair_manifest_sha256",
        ):
            value = str(getattr(args, name))
            if re.fullmatch(r"[0-9a-f]{64}", value) is None:
                parser.error(f"--{name.replace('_', '-')} must be lowercase SHA-256")
        if not math.isfinite(args.render_timeout) or args.render_timeout <= 0.0:
            parser.error("--render-timeout must be finite and positive")
        if not 1 <= args.gyoto_workers <= 64:
            parser.error("--gyoto-workers must be within [1,64]")
    return args


def output_artifact_ledger(root: Path) -> dict[str, Any]:
    root_info = _validate_private_directory(root)
    rows: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*")):
        info = os.lstat(path)
        relative = path.relative_to(root).as_posix()
        if stat.S_ISLNK(info.st_mode) or info.st_uid != os.getuid():
            raise PreparationError(
                f"scientific output contains an unowned/symlink object: {relative}"
            )
        if stat.S_ISDIR(info.st_mode):
            continue
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_dev != root_info.st_dev
        ):
            raise PreparationError(
                f"scientific output artifact failed file checks: {relative}"
            )
        rows.append(
            {
                "path": relative,
                "bytes": info.st_size,
                "sha256": sha256_file(path),
            }
        )
    return {
        "scope": "all regular artifacts before the final report",
        "root": str(root),
        "fileCount": len(rows),
        "aggregateSHA256": canonical_sha256(rows),
        "files": rows,
    }


def main() -> int:
    args = parse_args()
    script_path = Path(__file__).resolve()
    source_start = {
        "script": stable_source_snapshot(script_path),
        "contract": stable_source_snapshot(CONTRACT_PATH),
        "documentation": stable_source_snapshot(CONTRACT_DOCUMENT_PATH),
        "contractDocumentation": stable_source_snapshot(CONTRACT_DETAIL_PATH),
    }
    out_dir = create_fresh_private_output_directory(args.out_dir)
    contract = load_contract(source_start["contract"]["bytes"])
    fixtures = self_test(contract)
    mode = (
        "self-test"
        if args.self_test
        else "prepare-only"
        if args.prepare_only
        else "full-compare"
    )
    external: dict[str, Any] = {
        "executed": False,
        "passed": False,
        "reason": "self-test mode does not compile external code",
    }
    full: dict[str, Any] = {
        "executed": False,
        "passed": False,
        "reason": "full comparison not requested",
    }
    failure: dict[str, Any] | None = None
    if args.prepare_only and fixtures["passed"]:
        try:
            external = {
                "executed": True,
                **preparation(args, out_dir),
            }
        except Exception as error:
            failure = {
                "type": type(error).__name__,
                "message": str(error),
            }
            external = {
                "executed": False,
                "passed": False,
                "failure": failure,
            }
    elif args.full_compare and fixtures["passed"]:
        try:
            full = {
                "executed": True,
                **full_comparison(args, out_dir, contract),
            }
            external = {
                "executed": True,
                "passed": full["externalPreparation"]["passed"],
                **full["externalPreparation"],
            }
        except Exception as error:
            failure = {
                "type": type(error).__name__,
                "message": str(error),
            }
            full = {
                "executed": False,
                "passed": False,
                "failure": failure,
            }

    source_end: dict[str, Any] = {}
    integrity_failures: list[dict[str, str]] = []
    expected_document_hashes = {
        "documentation": CONTRACT_SUMMARY_SHA256,
        "contractDocumentation": CONTRACT_DETAIL_SHA256,
    }
    for role, expected_hash in expected_document_hashes.items():
        if source_start[role]["sha256"] != expected_hash:
            integrity_failures.append(
                {
                    "id": f"{role.upper()}_DIGEST_NOT_AUTHORIZED",
                    "message":
                        "documentation bytes differ from the validator-bound "
                        "digest",
                }
            )
    for role, snapshot in source_start.items():
        stable, current = source_snapshot_stable(snapshot)
        source_end[role] = current
        if not stable:
            integrity_failures.append(
                {
                    "id": f"{role.upper()}_CHANGED_DURING_EXECUTION",
                    "message":
                        "start/end bytes or filesystem identity differed",
                }
            )
    try:
        artifact_ledger = output_artifact_ledger(out_dir)
    except Exception as error:
        artifact_ledger = {
            "scope": "all regular artifacts before the final report",
            "root": str(out_dir),
            "passed": False,
            "failure": f"{type(error).__name__}: {error}",
        }
        integrity_failures.append(
            {
                "id": "OUTPUT_ARTIFACT_LEDGER_FAILED",
                "message": f"{type(error).__name__}: {error}",
            }
        )

    passed = not integrity_failures and fixtures["passed"] and (
        args.self_test
        or (args.prepare_only and external.get("passed") is True)
        or (args.full_compare and full.get("passed") is True)
    )
    status = (
        "BLOCKED-VALIDATOR-INTEGRITY"
        if integrity_failures
        else "PASS-SELF-TEST-NO-PROMOTION"
        if args.self_test and passed
        else "PASS-PREPARATION-NO-PROMOTION"
        if args.prepare_only and passed
        else "PASS-SCOPED-FAIL-PROMOTION"
        if args.full_compare and passed
        else "BLOCKED-RENDERER-SOURCE-DRIFT-FAIL-PROMOTION"
        if (
            args.full_compare
            and full.get("executed") is True
            and (
                full.get("gates", {}).get(
                    "renderer_product_source_current_revalidated_after_run"
                )
                is False
                or full.get("gates", {}).get(
                    "renderer_source_aggregate_stable_during_run"
                )
                is False
            )
        )
        else "BLOCKED-HIGH-RES-PRODUCTION-VALIDITY-FAIL-PROMOTION"
        if (
            args.full_compare
            and full.get("executed") is True
            and full.get("productionHighResolutionValidityGuard", {}).get(
                "passed"
            )
            is False
        )
        else "BLOCKED-CONVERGENCE-FAIL-PROMOTION"
        if (
            args.full_compare
            and full.get("executed") is True
            and full.get("convergencePassed") is False
        )
        else "FAIL-FULL-COMPARISON"
        if args.full_compare
        else "FAIL-PREPARATION"
    )
    production_compared = bool(
        args.full_compare and full.get("executed") is True
    )
    if args.full_compare:
        blockers = [
            "this is only a Schwarzschild static finite-observer analytic-thin scoped benchmark",
            "both collision-derived spectra use this validator's common binary64 radiometry; the renderer spectral shader is not independently compared",
            "the renderer does not yet echo the benchmark attempt nonce into its metadata",
            "no signed predeclared resolved-case digest authorizes this exact corpus",
            "the linked Gyoto objects/libraries are hash-recorded but were not rebuilt from the pin by this run",
            "the signed evidence workflow has not adopted this validator version",
            "content-addressed signed validator re-execution remains closed",
            "the standalone report pathname is diagnostic; only its FD-derived receipt is bound, and same-UID post-check rename persistence is not guaranteed",
        ]
        if not passed:
            blockers.insert(
                0,
                (
                    "the mandatory 384x256 production validity guard emitted "
                    "nonphysical terminals"
                    if full.get(
                        "productionHighResolutionValidityGuard", {}
                    ).get("passed")
                    is False
                    else "one or more predeclared production/external "
                    "comparison or convergence gates failed"
                    if full.get("executed") is True
                    else "the full comparison could not execute"
                ),
            )
    else:
        blockers = [
            "fresh source-bound safe-precise Release product and collision64 ladders are absent",
            "the renderer spectral shader and an independent radiometry implementation are absent",
            "no signed predeclared resolved-case digest authorizes this exact corpus",
            "production and Gyoto integrator ladders have not been compared",
            "production and Gyoto pixel-quadrature ladders have not been compared",
            "the linked Gyoto objects/libraries were hash-recorded but not rebuilt from the pin by this preparation run",
            "the signed evidence workflow has not adopted this validator version",
            "content-addressed signed validator re-execution remains closed",
            "the standalone report pathname is diagnostic; only its FD-derived receipt is bound, and same-UID post-check rename persistence is not guaranteed",
        ]
    report = {
        "schema": REPORT_SCHEMA,
        "generatedUTC": dt.datetime.now(dt.timezone.utc).isoformat(),
        "benchmark": "finite-observer NT spectrum via pinned Gyoto + SIM5",
        "mode": mode,
        "status": status,
        "passed": passed,
        "claimProfile": CLAIM_PROFILE,
        "productionRendererSpectrumCompared": False,
        "rendererSpectralShaderCompared": False,
        "productionCollisionPrimitivesCompared": production_compared,
        "productionCollisionDerivedSpectrumCompared": production_compared,
        "commonRadiometryIndependentlyValidated": False,
        "productionRawSpectrumCompared": False,
        "externalFiniteObserverSpectrumComputed": production_compared,
        "normalizationFitted": False,
        "nt1PromotionPassed": False,
        "scientificPromotionPassed": False,
        "fullRendererPromotion": False,
        "wholeRendererPromotionAllowed": False,
        "currentEvidenceValidatorAdoptsThisContract": False,
        "contract": {
            "path": str(CONTRACT_PATH),
            "sha256": source_start["contract"]["sha256"],
            "canonicalSHA256": canonical_sha256(contract),
            "schema": contract.get("schema"),
            "startIdentity": {
                key: value
                for key, value in source_start["contract"].items()
                if key != "bytes"
            },
            "endIdentity": source_end["contract"],
            "stableDuringExecution": source_end["contract"]["stable"],
        },
        "documentation": {
            "summary": {
                "startIdentity": {
                    key: value
                    for key, value in source_start["documentation"].items()
                    if key != "bytes"
                },
                "endIdentity": source_end["documentation"],
                "stableDuringExecution":
                    source_end["documentation"]["stable"],
            },
            "detail": {
                "startIdentity": {
                    key: value
                    for key, value
                    in source_start["contractDocumentation"].items()
                    if key != "bytes"
                },
                "endIdentity": source_end["contractDocumentation"],
                "stableDuringExecution":
                    source_end["contractDocumentation"]["stable"],
            },
        },
        "selfTest": fixtures,
        "externalPreparation": external,
        "fullComparison": full,
        "blockers": blockers,
        "integrityFailures": integrity_failures,
        "preReportArtifactLedger": artifact_ledger,
        "provenance": {
            "script": str(script_path),
            "scriptSHA256": source_start["script"]["sha256"],
            "scriptStartIdentity": {
                key: value
                for key, value in source_start["script"].items()
                if key != "bytes"
            },
            "scriptEndIdentity": source_end["script"],
            "scriptStableDuringExecution": source_end["script"]["stable"],
            "invocation": [
                str(Path(sys.executable).resolve()),
                str(script_path),
                *sys.argv[1:],
            ],
            "host": host_provenance(args),
        },
        "failure": failure,
    }
    report_path = out_dir / (
        "nt_finite_observer_gyoto_sim5_benchmark.json"
        if args.full_compare
        else "nt_finite_observer_gyoto_sim5_preparation.json"
    )
    report_publication = atomic_json(report_path, report)
    summary = {
        "status": status,
        "passed": passed,
        "productionRendererSpectrumCompared": False,
        "productionCollisionDerivedSpectrumCompared": production_compared,
        "nt1PromotionPassed": False,
        "scientificPromotionPassed": False,
        "report": str(report_path),
        "reportSHA256": report_publication["sha256"],
        "reportBytes": report_publication["bytes"],
        "reportDevice": report_publication["device"],
        "reportInode": report_publication["inode"],
        "reportHeldInodeAndDigestVerifiedAtPublication":
            report_publication[
                "reportHeldInodeAndDigestVerifiedAtPublication"
            ],
        "reportNominalNamespaceMatchedDuringRebindCheck":
            report_publication["nominalNamespaceMatchedDuringRebindCheck"],
        "reportNominalPathPersistenceGuaranteed":
            report_publication["nominalPathPersistenceGuaranteed"],
    }
    if not args.quiet:
        print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
