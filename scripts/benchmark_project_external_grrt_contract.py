#!/usr/bin/env python3
"""Fail-closed project/IPOLE/Blacklight GRRT promotion-contract audit.

This benchmark deliberately separates two questions:

1. did the pinned pristine external programs and the project renderer execute;
2. are their inputs, coefficients, camera, sampled plasma, terminal products,
   and output units identical enough that image numbers may be scored as a
   scientific-promotion comparison?

The second question is answered *before* the project render starts.  A failed
identity gate prevents image/flux/tau numbers from being scored even when all
programs happen to produce attractive, correlated images.  A project render
may still be requested as a non-comparable diagnostic probe.  Patched external
code is never accepted as independent coefficient validation.

The current intended use is the public Illinois/KHARMA SANE a=+0.5 dump and
the provenance-locked output of ``benchmark_external_grrt_common_snapshot.py``.
That external result is already an IPOLE/Blacklight FAIL-PROMOTION diagnostic:
IPOLE's pristine unpolarized lane forces the Leung+ thermal fit, whereas the
project RT-COV-1b lane uses the pinned Dexter fit only in its strict hot-domain
subdomain.  The project also consumes a finite cylindrical resampling rather
than the native FMKS primitive grid.  These differences are blockers, not
parameters that this harness is allowed to fit away.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import struct
import subprocess
import sys
import time
from typing import Any, Iterable, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "docs/realism/external_grrt_comparator_contract_v1.json"
BUILDER = ROOT / "Blackhole/scripts/build_grmhd_volumes.py"
PAIR_INPUTS = ROOT / "scripts/renderer_product_pair_inputs.xcfilelist"

DEFAULT_OUT = Path("/private/tmp/bh_project_external_grrt_promotion_contract")
DEFAULT_SNAPSHOT = Path("/private/tmp/blackhole_external_grmhd_v3/torus.out0.05000.h5")
DEFAULT_EXTERNAL_REPORT = Path(
    "/private/tmp/bh_external_grrt_common_snapshot_final/"
    "external_grrt_common_snapshot_report.json"
)
DEFAULT_EXTERNAL_MANIFEST = Path(
    "/private/tmp/bh_external_grrt_common_snapshot_final/final_manifest.json"
)

EXPECTED_SNAPSHOT_SHA256 = "80c258fbdae757409179b5dfcdb216ad33b9fc6d50866f441b36f08e950dc7ba"
EXPECTED_SNAPSHOT_BYTES = 151_038_200
EXPECTED_IPOLE_COMMIT = "7f7a482cf91125aeeeb9c431485bba680e8941d7"
EXPECTED_BLACKLIGHT_COMMIT = "a7c721529d45a767ae51b9b965ebb93483fd1995"

G_CGS = 6.67430e-8
C_CGS = 2.99792458e10
M_PROTON_PROJECT_G = 1.67262192369e-24
M_ELECTRON_PROJECT_G = 9.1093837015e-28

COLLISION64 = struct.Struct("<IffI4f4f4f")
TERMINALS = (
    "unset",
    "diskHit",
    "horizonCapture",
    "outerEscape",
    "invalidState",
    "stepLimit",
    "adaptiveRejectLimit",
)


class BenchmarkError(RuntimeError):
    """A provenance, contract, or harness-mechanics failure."""


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha256(payload: Any) -> str:
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return sha256_bytes(encoded)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False)
        + "\n",
        encoding="utf-8",
    )


def require(condition: bool, message: str) -> None:
    if not condition:
        raise BenchmarkError(message)


def close(a: float, b: float, *, rel: float = 2.0e-12, abs_: float = 0.0) -> bool:
    return math.isfinite(a) and math.isfinite(b) and math.isclose(a, b, rel_tol=rel, abs_tol=abs_)


def numeric_or_nan(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError, OverflowError):
        return math.nan


def reset_private_tmp(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    private_tmp = Path("/private/tmp").resolve()
    try:
        relative = resolved.relative_to(private_tmp)
    except ValueError as exc:
        raise BenchmarkError(f"evidence output must be below /private/tmp: {resolved}") from exc
    require(bool(relative.parts), "evidence output must not be /private/tmp itself")
    if resolved.exists():
        require(not resolved.is_symlink(), f"refusing symlinked evidence output: {resolved}")
        shutil.rmtree(resolved)
    resolved.mkdir(parents=True)
    return resolved


def run_logged(
    command: Sequence[str],
    *,
    log: Path,
    timeout: float,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        completed = subprocess.run(
            list(command),
            cwd=ROOT,
            env=dict(env) if env is not None else None,
            text=True,
            capture_output=True,
            check=False,
            timeout=timeout,
        )
        timed_out = False
    except subprocess.TimeoutExpired as exc:
        completed = subprocess.CompletedProcess(
            list(command),
            124,
            stdout=(exc.stdout or "") if isinstance(exc.stdout, str) else "",
            stderr=(exc.stderr or "") if isinstance(exc.stderr, str) else "",
        )
        timed_out = True
    elapsed = time.perf_counter() - started
    text = (
        "$ " + shlex.join(command)
        + f"\n\nelapsedSeconds={elapsed:.9f}\nreturnCode={completed.returncode}"
        + f"\ntimedOut={str(timed_out).lower()}\n\nSTDOUT\n{completed.stdout}"
        + f"\nSTDERR\n{completed.stderr}"
    )
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(text, encoding="utf-8")
    return {
        "command": list(command),
        "returnCode": completed.returncode,
        "timedOut": timed_out,
        "elapsedSeconds": elapsed,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
        "log": str(log),
        "logSHA256": sha256_file(log),
    }


def git_output(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def renderer_source_ledger() -> dict[str, Any]:
    entries = PAIR_INPUTS.read_text(encoding="utf-8").splitlines()
    prefix = "$(SRCROOT)/"
    require(entries and entries == sorted(entries), "renderer source file list is empty or unsorted")
    require(len(entries) == len(set(entries)), "renderer source file list contains duplicates")
    rows: list[dict[str, Any]] = []
    aggregate = hashlib.sha256()
    for entry in entries:
        require(entry.startswith(prefix), f"renderer source entry is outside SRCROOT: {entry}")
        relative = entry[len(prefix):]
        path = ROOT / relative
        require(path.is_file() and not path.is_symlink(), f"renderer source is missing: {path}")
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
        "selection": "renderer-product-pair-xcfilelist-v1",
        "fileList": str(PAIR_INPUTS),
        "count": len(rows),
        "aggregateSHA256": aggregate.hexdigest(),
        "files": rows,
    }


def repository_state(out: Path, label: str) -> dict[str, Any]:
    head = git_output("rev-parse", "HEAD")
    branch = git_output("branch", "--show-current")
    status = git_output("status", "--porcelain=v1", "--untracked-files=all")
    patch = subprocess.run(
        ["git", "diff", "--binary", "HEAD", "--"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    require(head.returncode == 0 and status.returncode == 0 and patch.returncode == 0, "git provenance failed")
    status_path = out / "provenance" / f"git_status_{label}.txt"
    patch_path = out / "provenance" / f"git_diff_binary_{label}.patch"
    status_path.parent.mkdir(parents=True, exist_ok=True)
    status_path.write_text(status.stdout, encoding="utf-8")
    patch_path.write_bytes(patch.stdout)

    untracked_rows: list[dict[str, Any]] = []
    untracked = git_output("ls-files", "--others", "--exclude-standard", "-z")
    require(untracked.returncode == 0, "git untracked-source query failed")
    source_suffixes = {".swift", ".metal", ".metalh", ".py", ".sh", ".json", ".md", ".xcfilelist", ".pbxproj"}
    for relative in sorted(filter(None, untracked.stdout.split("\0"))):
        path = ROOT / relative
        if path.is_file() and path.suffix.lower() in source_suffixes:
            untracked_rows.append(
                {"path": relative, "bytes": path.stat().st_size, "sha256": sha256_file(path)}
            )
    source_ledger = renderer_source_ledger()
    return {
        "head": head.stdout.strip(),
        "branch": branch.stdout.strip() if branch.returncode == 0 else None,
        "dirty": bool(status.stdout),
        "statusPath": str(status_path),
        "statusSHA256": sha256_file(status_path),
        "dirtyPatchPath": str(patch_path),
        "dirtyPatchSHA256": sha256_file(patch_path),
        "untrackedSourceCount": len(untracked_rows),
        "untrackedSourceLedger": untracked_rows,
        "untrackedSourceAggregateSHA256": canonical_sha256(untracked_rows),
        "rendererSources": source_ledger,
    }


def product_state(binary: Path) -> dict[str, Any]:
    binary = binary.expanduser().resolve()
    metallib = binary.with_name("default.metallib")
    manifest = binary.with_name("renderer_product_pair_v1.json")
    require(binary.is_file() and os.access(binary, os.X_OK), f"renderer executable missing: {binary}")
    require(metallib.is_file() and manifest.is_file(), "renderer adjacent product triplet is incomplete")
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    binary_hash = sha256_file(binary)
    metallib_hash = sha256_file(metallib)
    manifest_hash = sha256_file(manifest)
    source = renderer_source_ledger()
    self_consistent = (
        payload.get("schema") == "blackhole-renderer-product-pair-v1"
        and payload.get("executableFileName") == binary.name
        and payload.get("metalLibraryFileName") == metallib.name
        and payload.get("executableSHA256") == binary_hash
        and payload.get("metalLibrarySHA256") == metallib_hash
        and payload.get("metalMathMode") == "safe-precise"
    )
    source_current = (
        payload.get("sourceSelection") == source["selection"]
        and payload.get("sourceFileCount") == source["count"]
        and payload.get("sourceAggregateSHA256") == source["aggregateSHA256"]
    )
    build_contract_run = subprocess.run(
        [str(binary), "--print-build-contract"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
        timeout=10,
    )
    try:
        build_contract = json.loads(build_contract_run.stdout) if build_contract_run.returncode == 0 else None
    except json.JSONDecodeError:
        build_contract = None
    build_contract_valid = (
        isinstance(build_contract, dict)
        and build_contract.get("schema") == "blackhole-renderer-build-contract-v3"
        and build_contract.get("productPairManifestSHA256") == manifest_hash
        and build_contract.get("executableSHA256") == binary_hash
        and build_contract.get("sourceAggregateSHA256") == payload.get("sourceAggregateSHA256")
    )
    return {
        "binary": str(binary),
        "binaryBytes": binary.stat().st_size,
        "binarySHA256": binary_hash,
        "metallib": str(metallib),
        "metallibBytes": metallib.stat().st_size,
        "metallibSHA256": metallib_hash,
        "pairManifest": str(manifest),
        "pairManifestSHA256": manifest_hash,
        "pairManifestPayload": payload,
        "safePreciseTripletSelfConsistent": self_consistent,
        "sourceAggregateMatchesCurrentRendererSources": source_current,
        "currentRendererSourceAggregateSHA256": source["aggregateSHA256"],
        "buildContractReturnCode": build_contract_run.returncode,
        "buildContract": build_contract,
        "buildContractValid": build_contract_valid,
    }


def verify_external_package(report_path: Path, manifest_path: Path) -> dict[str, Any]:
    report_path = report_path.expanduser().resolve()
    manifest_path = manifest_path.expanduser().resolve()
    require(report_path.is_file() and manifest_path.is_file(), "external report package is incomplete")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    root = manifest_path.parent
    rows = manifest.get("files")
    require(isinstance(rows, list) and manifest.get("fileCount") == len(rows), "external final manifest malformed")
    failures: list[str] = []
    for row in rows:
        path = root / str(row.get("path", ""))
        if (
            not path.is_file()
            or path.stat().st_size != int(row.get("sizeBytes", -1))
            or sha256_file(path) != row.get("sha256")
        ):
            failures.append(str(row.get("path")))
    report_rows = [row for row in rows if row.get("path") == report_path.name]
    require(len(report_rows) == 1, "external report is not bound by its final manifest")
    require(not failures, f"external artifact manifest mismatch: {failures}")
    require(report.get("schemaVersion") == "blackhole.external-grrt-common-snapshot.v1", "external report schema mismatch")
    require(report.get("harnessExecutionPassed") is True, "external harness did not execute successfully")
    require(report.get("scientificPromotion") is False, "unexpected pre-promoted external report")
    require(report.get("codePins", {}).get("ipole") == EXPECTED_IPOLE_COMMIT, "IPOLE pin mismatch")
    require(report.get("codePins", {}).get("blacklight") == EXPECTED_BLACKLIGHT_COMMIT, "Blacklight pin mismatch")
    determinism = report.get("determinism", {})
    require(
        all(
            determinism.get(lane, {}).get("exact") is True
            for lane in ("ipoleScalar", "ipolePolarizedDexter", "blacklightScalar")
        ),
        "external numeric repeat payload is not exact",
    )
    return {
        "report": report,
        "reportPath": str(report_path),
        "reportSHA256": sha256_file(report_path),
        "finalManifestPath": str(manifest_path),
        "finalManifestSHA256": sha256_file(manifest_path),
        "verifiedArtifactCount": len(rows),
        "allArtifactHashesVerified": True,
    }


def camera_contract(external: Mapping[str, Any]) -> dict[str, Any]:
    camera = external["commonConfiguration"]["camera"]
    r_m = float(camera["rM"])
    theta = math.radians(float(camera["thetaDeg"]))
    phi = math.radians(float(camera["phiDeg"]))
    width_m = float(camera["fovWidthM"])
    fov_deg = math.degrees(2.0 * math.atan(width_m / (2.0 * r_m)))
    # The CLI camera factors are measured in r_s=2M.
    r_rs = 0.5 * r_m
    position_rs = [
        r_rs * math.sin(theta) * math.cos(phi),
        r_rs * math.sin(theta) * math.sin(phi),
        r_rs * math.cos(theta),
    ]
    return {
        "type": "pinhole",
        "positionBL": {"rM": r_m, "thetaDeg": math.degrees(theta), "phiDeg": math.degrees(phi)},
        "projectCartesianPositionRs": position_rs,
        "screenPhysicalWidthM": width_m,
        "fullAngularFOVDegrees": fov_deg,
        "resolution": list(external["commonConfiguration"]["resolution"]),
        "pixelCenterProject": "((index+0.5)/N)-0.5 on both axes",
        "rollDegrees": 0.0,
        "projection": {
            "project": "normalized screen direction (x*planeX+y*planeY-d*z), d from full angular CLI FOV",
            "external": "physical screen width at r_cam in pinned reference camera",
            "exactPerPixelRayEqualityProven": False,
        },
        "orientation": {
            "external": external.get("orientationContract", {}).get("declaredTransform"),
            "project": "planeX=cross(global+z,observer-radial); planeY=cross(radial,planeX)",
            "exactHandednessEqualityProven": False,
        },
        "tetrad": {
            "project": "ZAMO ObserverStateV1 at finite BL event",
            "ipole": "pinned model_tetrads camera tetrad; exact component equality to project not exported",
            "blacklight": "pinned camera initialization; exact component equality to project not exported",
            "exactEqualityProven": False,
        },
    }


def descriptor_for_reference(
    reference: str,
    *,
    external: Mapping[str, Any],
    camera: Mapping[str, Any],
    product: Mapping[str, Any],
    source_x3: Mapping[str, Any],
) -> dict[str, Any]:
    common = external["commonConfiguration"]
    units = common["units"]
    coefficient = external["coefficientDisclosure"]
    external_provenance = external["provenance"]
    expected_provenance = external_provenance["expected"]
    observed_provenance = external_provenance["observed"]
    attestation_key = (
        "ipoleSourceToBinaryAttestation"
        if reference == "ipole"
        else "blacklightSourceToBinaryAttestation"
    )
    archive_hash_key = (
        "ipoleArchiveSha256" if reference == "ipole" else "blacklightArchiveSha256"
    )
    executable_hash_key = (
        "ipoleExecutableSha256"
        if reference == "ipole"
        else "blacklightExecutableSha256"
    )
    image_id_key = "ipoleImageId" if reference == "ipole" else "blacklightImageId"
    build_attestation = external_provenance.get(attestation_key)
    checkpoint_identity = external.get("blacklightPristineCheckpointIdentity", {})
    checkpoint_attestations = checkpoint_identity.get("checkpointAttestations", {})
    checkpoint_mutations = checkpoint_identity.get("mutationControls", {})
    checkpoint_status_passed = (
        checkpoint_identity.get("status") == "PASS-IDENTITY-ARTIFACTS"
        and checkpoint_identity.get("externalSourcePatched") is False
    )
    checkpoint_strict_framing = (
        checkpoint_status_passed
        and isinstance(checkpoint_attestations, Mapping)
        and len(checkpoint_attestations) >= 2
        and all(
            isinstance(value, Mapping)
            and value.get("status") == "PASS-STRICT-FRAMING"
            and value.get("crossChecks", {}).get("bothExactEOF") is True
            for value in checkpoint_attestations.values()
        )
    )
    checkpoint_native_abi = checkpoint_identity.get("nativeABI", {})
    reference_container = external_provenance.get("containers", {}).get(
        reference, {}
    )
    runtime_input_identity = external_provenance.get("runtimeInputIdentity")
    reference_build_attested = (
        isinstance(build_attestation, Mapping)
        and build_attestation.get("status") == "PASS-BYTE-IDENTICAL"
        and build_attestation.get("byteIdentical") is True
        and build_attestation.get("sourceArchiveSha256")
        == observed_provenance.get(archive_hash_key)
        == expected_provenance.get(archive_hash_key)
        and build_attestation.get("suppliedExecutableSha256")
        == observed_provenance.get(executable_hash_key)
        == expected_provenance.get(executable_hash_key)
        and build_attestation.get("rebuiltExecutableSha256")
        == expected_provenance.get(executable_hash_key)
        and build_attestation.get("containerImageId")
        == expected_provenance.get(image_id_key)
    )
    observer = json.loads(json.dumps(camera))
    channels = list(external["snapshot"]["hdf5"]["channels"])
    project_mass_kg = float(units["blacklightLengthUnitCm"]) * C_CGS * C_CGS / G_CGS / 1000.0
    base = {
        "snapshot": {
            "expectedSHA256": EXPECTED_SNAPSHOT_SHA256,
            "projectSHA256": EXPECTED_SNAPSHOT_SHA256,
            "referenceSHA256": external["snapshot"]["sha256"],
            "datasetMappingProject": {
                "source": "prims[...,0:8]",
                "channels": channels,
                "consumer": (
                    "project builder performs one common native primitive query, reconstructs "
                    "derived fields afterward, then stores finite vol0/vol1 R-phi_BL-z textures"
                ),
            },
            "datasetMappingReference": {
                "source": "prims[...,0:8]",
                "channels": channels,
                "consumer": "pristine reference samples native FMKS primitives during tracing",
            },
            "datasetMappingEqualityProven": False,
        },
        "spacetime": {
            "signedSpinProject": 0.5,
            "signedSpinReference": float(external["snapshot"]["hdf5"]["spin"]),
            "projectMetricSignature": "(-,+,+,+)",
            "referenceMetricSignature": "(-,+,+,+)",
            "sourceCoordinatesProject": (
                "native FMKS/SPHERICAL_KS primitives queried once, post-interpolation physical "
                "closure, then finite cylindrical R-phi_BL-z storage"
            ),
            "sourceCoordinatesReference": "native FMKS/SPHERICAL_KS sampled by reference",
            "sampledPrimitiveRepresentationProject": (
                "48x64x48 finite cylindrical primitive-first interpolation/closure/crop"
            ),
            "sampledPrimitiveRepresentationReference": "native 288x128x128 FMKS primitive grid",
            "claimedSampledPrimitiveIdentity": False,
            "sourceX3GridProject": {
                **source_x3,
                "semanticSource": (
                    "SHA-bound HDF5 header/geom plus project builder declaration; actual fixture "
                    "metadata is checked after preprocessing"
                ),
                "semanticAttestationAvailable": True,
            },
            "sourceX3GridReference": {
                **source_x3,
                "semanticSource": (
                    "same SHA-bound HDF5 header/geom; the immutable external result package does "
                    "not export the reference interpolation origin/center semantics"
                ),
                "semanticAttestationAvailable": False,
            },
            "rendererOutputPhiGridProject": {
                "coordinate": "Boyer-Lindquist phi_BL",
                "nodeConvention": "phi_BL_j=2*pi*j/outputPhiBins",
                "periodicSeamConvention": "j modulo outputPhiBins; node zero lies on phi_BL=0 seam",
                "semanticAttestationAvailable": True,
            },
            "rendererOutputPhiGridReference": {
                "coordinate": "native FMKS ray sampling; no finite cylindrical output phi texture",
                "nodeConvention": "not-applicable-no-resampled-output-phi-grid",
                "periodicSeamConvention": "reference-native-coordinate interpolation",
                "semanticAttestationAvailable": True,
            },
            "nativeSnapshotQueryConventionProject": (
                "one native FMKS primitive query followed by finite cylindrical "
                "R-phi_BL-z resampling"
            ),
            "nativeSnapshotQueryConventionReference": (
                "pristine native FMKS query at each saved reference geodesic sample"
            ),
            "nativeSnapshotQueryConventionEqualityProven": False,
        },
        "observer": observer,
        "timing": {
            "snapshotTimeProject": float(external["snapshot"]["hdf5"]["time"]),
            "snapshotTimeReference": float(external["snapshot"]["hdf5"]["time"]),
            "project": "single instantaneous frozen-volume fast-light",
            "reference": "single-snapshot fast-light",
        },
        "units": {
            "blackHoleMassProject": {
                "value": project_mass_kg,
                "unit": "kg",
                "derivation": "M=r_g*c_project^2/G_project",
            },
            "lengthUnitCmProject": float(units["blacklightLengthUnitCm"]),
            "lengthUnitCmReference": float(units["blacklightLengthUnitCm"]),
            "rho0GPerCm3Project": float(units["rhoUnitGPerCm3"]),
            "rho0GPerCm3Reference": float(units["rhoUnitGPerCm3"]),
            "b0GaussProject": float(units["bUnitGauss"]),
            "b0GaussReference": float(units["bUnitGauss"]),
            "mUnitGProjectDerived": float(units["mUnitG"]),
            "mUnitGReference": float(units["mUnitG"]),
            "blackHoleMassPhysicalEqualityProven": False,
        },
        "plasma": {
            "compositionProject": "fully-ionized-hydrogen-X=1",
            "compositionReference": "fully-ionized-hydrogen-X=1",
            "compositionEqualityProven": True,
            "gammaFluidProject": float(common["electronClosure"]["snapshotGamma"]),
            "gammaFluidReference": float(common["electronClosure"]["snapshotGamma"]),
            "gammaIonProject": 5.0 / 3.0,
            "gammaIonReference": float(common["electronClosure"]["ionGamma"]),
            "gammaElectronProject": 4.0 / 3.0,
            "gammaElectronReference": float(common["electronClosure"]["electronGamma"]),
            "rLowProject": 1.0,
            "rLowReference": float(common["electronClosure"]["Rlow"]),
            "rHighProject": 20.0,
            "rHighReference": float(common["electronClosure"]["Rhigh"]),
            "betaCriticalProject": 1.0,
            "betaCriticalReference": float(common["electronClosure"]["betaCrit"]),
            "electronTemperatureProject": (
                "eht-r-beta-v1 after common native-primitive interpolation; exact gammas; "
                "no floors or ceilings"
            ),
            "electronTemperatureReference": "R_low/R_high beta closure on reference-native samples",
            "electronTemperatureLocalScalarEqualityProven": bool(
                common["electronClosure"].get("localPlasmaScalarsBitIdentical", False)
            ),
            "sigmaProject": "sigma=b_mu*b^mu/rho; sigma<=1 inclusive, checked after interpolation",
            "sigmaReference": "sigma_cut=1 in pristine reference native sampling",
            "magnetizationCutDefinitionAndApplicationOrderEqualityProven": False,
            "electronDensityDefinitionProject": {
                "canonicalFormula": "n_e=rho_cgs/m_p",
                "protonMassG": M_PROTON_PROJECT_G,
            },
        },
        "radiation": {
            "nuObsHzProject": 230.0e9,
            "nuObsHzReference": float(common["frequencyHz"]),
            "projectCoefficient": "Dexter thermal Maxwell-Juettner Stokes-I fit",
            "projectEmissivityFormulaAndConstants": {
                "formula": (
                    "j_nu=n_e*e^2*nu/(2*sqrt(3)*c*Theta_e^2)*"
                    "2.5651*(1+1.92*x^(-1/3)+0.9977*x^(-2/3))*exp(-1.8899*x^(1/3))"
                ),
                "x": "nu/(nu_c+1 Hz)",
                "electronChargeStatC": 4.80320680e-10,
                "electronMassG": 9.1093826e-28,
                "speedLightCmPerS": 2.99792458e10,
                "sourcePath": "Blackhole/Metal/VolumeTransport/grmhd.metal",
                "sourceSHA256": sha256_file(ROOT / "Blackhole/Metal/VolumeTransport/grmhd.metal"),
            },
            "projectCoefficientDomain": "strict Theta_e>3 and nu_emit/nu_c>1; finite outside-domain samples return exact zero",
            "projectAbsorption": "Kirchhoff alpha_nu=j_nu/B_nu in fluid-comoving Gaussian-cgs per-frequency units",
            "projectAbsorptivityFormulaAndConstants": {
                "formula": "alpha_nu=j_nu/B_nu; B_nu=(2*h*nu^3/c^2)/expm1(h*nu/(m_e*c^2*Theta_e))",
                "planckErgS": 6.6260693e-27,
                "electronMassG": 9.1093826e-28,
                "speedLightCmPerS": 2.99792458e10,
            },
            "projectBoundary": "zero incident observer-frequency radiance",
            "referenceBoundary": "reference default no imposed incident background",
        },
        "transfer": {
            "project": "binary32 invariant scalar foreground-transmittance recurrence on accepted DP5(4) dense segments",
            "reference": "pristine reference solver",
            "projectInvariantEquation": (
                "d(I_nu/nu^3)/d(lambda) with zero incident boundary and "
                "project-declared affine orientation"
            ),
            "referenceInvariantEquation": (
                "pristine reference transfer equation; exact boundary/affine "
                "orientation tuple not exported by the common report"
            ),
            "invariantEquationBoundaryAndAffineOrientationEqualityProven": False,
        },
        "terminals": {
            "projectOutput": "CollisionInfo64 disk/capture/escape/failure map with fail-closed full ledger",
            "referenceOutput": "external common report exports I_nu/tau but no common categorical terminal map",
            "referenceTerminalMapAvailable": False,
            "claimedReferenceTerminalMapAvailable": False,
        },
        "outputs": {
            "projectIntensity": "CollisionInfo64.v_disk.w, erg s^-1 cm^-2 Hz^-1 sr^-1",
            "referenceIntensity": "raw I_nu, erg s^-1 cm^-2 Hz^-1 sr^-1",
            "projectOpticalDepthAvailableInScoredRun": False,
            "referenceOpticalDepthAvailable": True,
            "projectSourceMaskOrEmissionWeightedLocationAvailable": False,
            "referenceSourceMaskOrEmissionWeightedLocationAvailable": False,
            "claimedProjectSourceMaskOrEmissionWeightedLocationAvailable": False,
            "claimedReferenceSourceMaskOrEmissionWeightedLocationAvailable": False,
            "projectSourceLocationDefinition": "not exported by the scored RT-COV-1b production record",
            "referenceSourceLocationDefinition": "not exported by the immutable external common report",
            "projectPixelSolidAngle": "not exported as an absolute-Jy production observable",
            "referencePixelSolidAngle": "constant small-angle screen area used by external report",
            "projectJyConversionAvailable": False,
            "referenceJyConversionAvailable": True,
        },
        "provenance": {
            "projectSafePreciseTriplet": bool(product["safePreciseTripletSelfConsistent"]),
            "projectSourceAggregateCurrent": bool(product["sourceAggregateMatchesCurrentRendererSources"]),
            "referenceSourceArchivePristineAndHashBound": True,
            "referenceExecutableHashBound": True,
            "referenceSourceToBinaryBuildAttestation": reference_build_attested,
            "referenceSourceToBinaryBuildAttestationEvidence": build_attestation,
            "patchedReference": False,
            "blacklightCheckpointDiagnosticOutputsAvailableEvidence": (
                checkpoint_status_passed
                and set(checkpoint_identity.get("outputMembersRequired", []))
                == {"directions", "tau", "emission", "lambda"}
            ),
            "blacklightCheckpointNativeABIExactEvidence": (
                checkpoint_status_passed
                and isinstance(checkpoint_native_abi, Mapping)
                and checkpoint_native_abi.get("status") == "PASS-NATIVE-ABI"
                and checkpoint_native_abi.get("expected")
                == checkpoint_native_abi.get("observed")
            ),
            "blacklightCheckpointSourceLedgerExactEvidence": (
                checkpoint_status_passed
                and isinstance(
                    external_provenance.get("source", {}).get(
                        "blacklightCheckpointFraming"
                    ),
                    Mapping,
                )
            ),
            "blacklightCheckpointStrictFramingEvidence": checkpoint_strict_framing,
            "blacklightCheckpointMutationControlsEvidence": checkpoint_mutations,
            "contentAddressedContainerRuntimeExactEvidence": (
                isinstance(reference_container, Mapping)
                and reference_container.get("id")
                == reference_container.get("contentAddressedRuntimeReference")
                == expected_provenance.get(image_id_key)
            ),
            # The full external common-snapshot report currently does not
            # publish before/after identities for every runtime input.  Its
            # final manifest protects the published package after the run, but
            # that is not the same claim; remain false until the report exports
            # the stronger attestation.
            "runtimeInputIdentityUnchangedEvidence": (
                isinstance(runtime_input_identity, Mapping)
                and runtime_input_identity.get("unchanged") is True
            ),
        },
    }
    if reference == "ipole":
        source_orientation = external["provenance"]["source"]["orientation"]
        base["units"]["lengthUnitCmReference"] = float(units["ipoleLengthUnitCm"])
        observer.update(
            {
                "pixelCenterReference": (
                    "horizontal=(i+0.5+xoff-0.01)/nx-0.5; "
                    "vertical=(j+0.5+yoff)/ny-0.5"
                ),
                "pixelCenterEqualityProven": False,
                "pixelCenterReferenceEvidence": source_orientation["ipolePixelAxes"],
            }
        )
        base["plasma"].update(
            {
                "electronDensityProject": "n_e=rho/(m_p_project) for X=1",
                "electronDensityReference": coefficient["electronDensityNormalization"]["ipoleFormula"],
                "electronDensityDefinitionReference": {
                    "canonicalFormula": "n_e=rho_cgs/(m_p+m_e)",
                    "protonMassG": float(
                        coefficient["electronDensityNormalization"]["ipoleProtonMassG"]
                    ),
                    "electronMassG": float(
                        coefficient["electronDensityNormalization"]["ipoleElectronMassG"]
                    ),
                },
                "electronDensityDefinitionEqualityProven": False,
            }
        )
        base["units"]["blackHoleMassReference"] = {
            "value": float(units["ipoleMassMsun"]),
            "unit": "reference-configured-solar-mass",
            "exactKgConversionConstantsAttested": False,
        }
        base["radiation"].update(
            {
                "referenceCoefficient": "Leung+ thermal fit forced by pristine IPOLE unpolarized lane",
                "referenceEmissivityFormulaAndConstants": {
                    "model": coefficient["effectiveModel"],
                    "sourceEvidence": coefficient["evidence"],
                    "exactFormulaAndConstantLedgerExported": False,
                },
                "referenceCoefficientDomain": "pristine IPOLE native domain and numerical floors",
                "referenceAbsorption": "pristine IPOLE unpolarized Kirchhoff implementation",
                "referenceAbsorptivityFormulaAndConstants": {
                    "model": "pristine IPOLE Bnu_inv Kirchhoff implementation",
                    "exactFormulaAndConstantLedgerExported": False,
                },
                "claimedCoefficientEquality": False,
            }
        )
    elif reference == "blacklight":
        source_orientation = external["provenance"]["source"]["orientation"]
        observer.update(
            {
                "pixelCenterReference": "((index+0.5)/N)-0.5 on both axes",
                "pixelCenterEqualityProven": True,
                "pixelCenterReferenceEvidence": source_orientation["blacklightPixelAxes"],
            }
        )
        base["plasma"].update(
            {
                "electronDensityProject": "n_e=rho/(m_p_project) for X=1",
                "electronDensityReference": coefficient["electronDensityNormalization"]["blacklightFormula"],
                "electronDensityDefinitionReference": {
                    "canonicalFormula": "n_e=rho_cgs/m_p",
                    "protonMassG": float(
                        coefficient["electronDensityNormalization"]["blacklightProtonMassG"]
                    ),
                },
                "electronDensityDefinitionEqualityProven": True,
            }
        )
        base["units"]["blackHoleMassReference"] = {
            "value": float(units["blacklightMassMsun"]),
            "unit": "reference-configured-solar-mass",
            "exactKgConversionConstantsAttested": False,
        }
        base["radiation"].update(
            {
                "referenceCoefficient": "pristine Blacklight thermal synchrotron implementation",
                "referenceEmissivityFormulaAndConstants": {
                    "model": "pristine Blacklight thermal synchrotron implementation",
                    "sourceFileSHA256": external["provenance"]["source"]["blacklight"]
                    ["src/radiation_integrator/simulation_coefficients.cpp"]["sha256"],
                    "exactFormulaAndConstantLedgerExported": False,
                },
                "referenceCoefficientDomain": "pristine Blacklight coefficient/cut policy",
                "referenceAbsorption": "pristine Blacklight thermal absorption implementation",
                "referenceAbsorptivityFormulaAndConstants": {
                    "model": "pristine Blacklight thermal absorption implementation",
                    "exactFormulaAndConstantLedgerExported": False,
                },
                "claimedCoefficientEquality": False,
            }
        )
    else:
        raise BenchmarkError(f"unknown reference descriptor: {reference}")
    return base


def evaluate_identity(descriptor: Mapping[str, Any]) -> dict[str, bool]:
    snapshot = descriptor["snapshot"]
    spacetime = descriptor["spacetime"]
    observer = descriptor["observer"]
    timing = descriptor["timing"]
    units = descriptor["units"]
    plasma = descriptor["plasma"]
    radiation = descriptor["radiation"]
    terminals = descriptor["terminals"]
    outputs = descriptor["outputs"]
    provenance = descriptor["provenance"]
    position = observer["positionBL"]
    resolution = observer["resolution"]
    external_width = float(observer["screenPhysicalWidthM"])
    expected_fov = math.degrees(2.0 * math.atan(external_width / (2.0 * float(position["rM"]))))
    source_x3_project = spacetime["sourceX3GridProject"]
    source_x3_reference = spacetime["sourceX3GridReference"]
    output_phi_project = spacetime["rendererOutputPhiGridProject"]
    output_phi_reference = spacetime["rendererOutputPhiGridReference"]
    checks = {
        "snapshotSHA256Exact": (
            snapshot["projectSHA256"] == snapshot["referenceSHA256"] == snapshot["expectedSHA256"]
        ),
        "snapshotDatasetMappingExact": (
            snapshot.get("datasetMappingEqualityProven") is True
            and canonical_sha256(snapshot["datasetMappingProject"])
            == canonical_sha256(snapshot["datasetMappingReference"])
        ),
        "signedSpinExact": close(float(spacetime["signedSpinProject"]), float(spacetime["signedSpinReference"]), rel=0.0, abs_=0.0),
        "metricSignatureExact": spacetime["projectMetricSignature"] == spacetime["referenceMetricSignature"],
        "sampledPrimitiveFieldRepresentationExact": (
            spacetime["sampledPrimitiveRepresentationProject"]
            == spacetime["sampledPrimitiveRepresentationReference"]
            and spacetime.get("claimedSampledPrimitiveIdentity") is True
        ),
        "sourceX3StartDxCellCenterConventionExact": (
            source_x3_project.get("semanticAttestationAvailable") is True
            and source_x3_reference.get("semanticAttestationAvailable") is True
            and int(source_x3_project["n3"]) == int(source_x3_reference["n3"])
            and close(
                float(source_x3_project["startx3"]),
                float(source_x3_reference["startx3"]),
                rel=0.0,
                abs_=0.0,
            )
            and close(
                float(source_x3_project["dx3"]),
                float(source_x3_reference["dx3"]),
                rel=0.0,
                abs_=0.0,
            )
            and close(
                float(source_x3_project["periodicSpan"]),
                float(source_x3_reference["periodicSpan"]),
                rel=0.0,
                abs_=0.0,
            )
            and source_x3_project["cellCenterConvention"]
            == source_x3_reference["cellCenterConvention"]
            and source_x3_project["periodicSeamConvention"]
            == source_x3_reference["periodicSeamConvention"]
        ),
        "rendererOutputPhiNodeConventionExact": (
            output_phi_project.get("semanticAttestationAvailable") is True
            and output_phi_reference.get("semanticAttestationAvailable") is True
            and output_phi_project["coordinate"] == output_phi_reference["coordinate"]
            and output_phi_project["nodeConvention"] == output_phi_reference["nodeConvention"]
            and output_phi_project["periodicSeamConvention"]
            == output_phi_reference["periodicSeamConvention"]
        ),
        "nativeSnapshotQueryConventionExact": (
            spacetime.get("nativeSnapshotQueryConventionEqualityProven") is True
            and spacetime["nativeSnapshotQueryConventionProject"]
            == spacetime["nativeSnapshotQueryConventionReference"]
        ),
        "cameraPositionFOVProjectionExact": (
            resolution == [16, 16]
            and close(float(observer["fullAngularFOVDegrees"]), expected_fov)
            and close(float(position["rM"]), 1000.0)
            and close(float(position["thetaDeg"]), 17.0)
            and close(float(position["phiDeg"]), 0.0, abs_=1.0e-15)
            and observer["projection"].get("exactPerPixelRayEqualityProven") is True
        ),
        "cameraPixelCentersExact": (
            observer.get("pixelCenterEqualityProven") is True
            and observer["pixelCenterProject"] == observer["pixelCenterReference"]
        ),
        "cameraTetradAndAxesExact": (
            observer["tetrad"].get("exactEqualityProven") is True
            and observer["orientation"].get("exactHandednessEqualityProven") is True
        ),
        "fastLightSnapshotTimeExact": (
            close(float(timing["snapshotTimeProject"]), float(timing["snapshotTimeReference"]), rel=0.0, abs_=0.0)
            and "fast-light" in str(timing["project"])
            and "fast-light" in str(timing["reference"])
        ),
        "lengthDensityMagneticUnitsExact": all(
            close(float(units[left]), float(units[right]))
            for left, right in (
                ("lengthUnitCmProject", "lengthUnitCmReference"),
                ("rho0GPerCm3Project", "rho0GPerCm3Reference"),
                ("b0GaussProject", "b0GaussReference"),
                ("mUnitGProjectDerived", "mUnitGReference"),
            )
        ),
        "blackHoleGeometrizedLengthScaleExact": (
            math.isfinite(float(units["lengthUnitCmProject"]))
            and float(units["lengthUnitCmProject"]) > 0.0
            and close(
                float(units["lengthUnitCmProject"]),
                float(units["lengthUnitCmReference"]),
                rel=0.0,
                abs_=0.0,
            )
        ),
        "plasmaCompositionExact": (
            plasma.get("compositionEqualityProven") is True
            and plasma["compositionProject"] == plasma["compositionReference"]
        ),
        "electronClosureParametersExact": all(
            close(float(plasma[left]), float(plasma[right]))
            for left, right in (
                ("gammaFluidProject", "gammaFluidReference"),
                ("gammaIonProject", "gammaIonReference"),
                ("gammaElectronProject", "gammaElectronReference"),
                ("rLowProject", "rLowReference"),
                ("rHighProject", "rHighReference"),
                ("betaCriticalProject", "betaCriticalReference"),
            )
        ),
        "electronTemperatureClosureAndLocalScalarsExact": (
            plasma.get("electronTemperatureLocalScalarEqualityProven") is True
            and plasma["electronTemperatureProject"] == plasma["electronTemperatureReference"]
        ),
        "electronDensityDefinitionExact": (
            plasma.get("electronDensityDefinitionEqualityProven") is True
            and canonical_sha256(plasma["electronDensityDefinitionProject"])
            == canonical_sha256(plasma["electronDensityDefinitionReference"])
        ),
        "magnetizationCutDefinitionAndApplicationOrderExact": (
            plasma.get("magnetizationCutDefinitionAndApplicationOrderEqualityProven") is True
            and plasma["sigmaProject"] == plasma["sigmaReference"]
        ),
        "observerFrequencyExact": close(float(radiation["nuObsHzProject"]), float(radiation["nuObsHzReference"]), rel=0.0, abs_=0.0),
        "emissivityAbsorptionFormulaConstantsExact": (
            radiation["projectCoefficient"] == radiation["referenceCoefficient"]
            and radiation["projectAbsorption"] == radiation["referenceAbsorption"]
            and radiation["referenceEmissivityFormulaAndConstants"].get(
                "exactFormulaAndConstantLedgerExported"
            )
            is True
            and radiation["referenceAbsorptivityFormulaAndConstants"].get(
                "exactFormulaAndConstantLedgerExported"
            )
            is True
            and canonical_sha256(radiation["projectEmissivityFormulaAndConstants"])
            == canonical_sha256(radiation["referenceEmissivityFormulaAndConstants"])
            and canonical_sha256(radiation["projectAbsorptivityFormulaAndConstants"])
            == canonical_sha256(radiation["referenceAbsorptivityFormulaAndConstants"])
        ),
        "coefficientDomainPolicyExact": radiation["projectCoefficientDomain"] == radiation["referenceCoefficientDomain"],
        "incidentBoundaryConditionExact": radiation["projectBoundary"] == radiation["referenceBoundary"],
        "transferEquationBoundaryAndAffineOrientationExact": (
            descriptor["transfer"].get(
                "invariantEquationBoundaryAndAffineOrientationEqualityProven"
            )
            is True
            and descriptor["transfer"]["projectInvariantEquation"]
            == descriptor["transfer"]["referenceInvariantEquation"]
            and radiation["projectBoundary"] == radiation["referenceBoundary"]
        ),
        "terminalClassificationAndMapExact": (
            terminals.get("referenceTerminalMapAvailable") is True
            and terminals.get("claimedReferenceTerminalMapAvailable") is True
        ),
        "rawIntensityUnitsExact": outputs["projectIntensity"].endswith("erg s^-1 cm^-2 Hz^-1 sr^-1")
        and outputs["referenceIntensity"].endswith("erg s^-1 cm^-2 Hz^-1 sr^-1"),
        "opticalDepthOutputExact": (
            outputs["projectOpticalDepthAvailableInScoredRun"] is True
            and outputs["referenceOpticalDepthAvailable"] is True
        ),
        "sourceMaskOrEmissionWeightedLocationExact": (
            outputs["projectSourceMaskOrEmissionWeightedLocationAvailable"] is True
            and outputs["referenceSourceMaskOrEmissionWeightedLocationAvailable"] is True
            and outputs["projectSourceLocationDefinition"]
            == outputs["referenceSourceLocationDefinition"]
        ),
        "pixelSolidAngleAndJyExact": (
            outputs["projectJyConversionAvailable"] is True
            and outputs["referenceJyConversionAvailable"] is True
            and outputs["projectPixelSolidAngle"] == outputs["referencePixelSolidAngle"]
        ),
        "blacklightCheckpointDiagnosticOutputsAvailable": (
            provenance.get(
                "blacklightCheckpointDiagnosticOutputsAvailableEvidence"
            )
            is True
        ),
        "blacklightCheckpointNativeABIExact": (
            provenance.get("blacklightCheckpointNativeABIExactEvidence") is True
        ),
        "blacklightCheckpointSourceLedgerExact": (
            provenance.get("blacklightCheckpointSourceLedgerExactEvidence") is True
        ),
        "blacklightCheckpointStrictFraming": (
            provenance.get("blacklightCheckpointStrictFramingEvidence") is True
        ),
        "contentAddressedContainerRuntimeExact": (
            provenance.get("contentAddressedContainerRuntimeExactEvidence") is True
        ),
        "pristineReferenceSourceAndBinaryAttested": (
            provenance["referenceSourceArchivePristineAndHashBound"] is True
            and provenance["referenceExecutableHashBound"] is True
            and provenance["referenceSourceToBinaryBuildAttestation"] is True
            and provenance["patchedReference"] is False
        ),
        "projectSafePreciseCurrentSourceProduct": (
            provenance["projectSafePreciseTriplet"] is True
            and provenance["projectSourceAggregateCurrent"] is True
        ),
        "runtimeInputIdentityUnchanged": (
            provenance.get("runtimeInputIdentityUnchangedEvidence") is True
        ),
    }
    return checks


def mutation_controls(descriptor: Mapping[str, Any]) -> dict[str, Any]:
    # JSON round-tripping makes independent deep copies and prevents accidental
    # aliasing from allowing a mutation to change the baseline descriptor.
    def clone() -> dict[str, Any]:
        return json.loads(json.dumps(descriptor))

    controls: dict[str, bool] = {}
    mutated = clone()
    mutated["snapshot"]["referenceSHA256"] = "0" * 64
    controls["snapshot_sha_mismatch_detected"] = not evaluate_identity(mutated)["snapshotSHA256Exact"]

    mutated = clone()
    mutated["observer"]["pixelCenterReference"] = mutated["observer"]["pixelCenterProject"]
    mutated["observer"]["pixelCenterEqualityProven"] = True
    pixel_center_baseline = evaluate_identity(mutated)["cameraPixelCentersExact"]
    mutated["observer"]["pixelCenterReference"] = "index/N edge samples"
    controls["camera_pixel_center_mismatch_detected"] = (
        pixel_center_baseline and not evaluate_identity(mutated)["cameraPixelCentersExact"]
    )

    mutated = clone()
    mutated["spacetime"]["sourceX3GridReference"] = json.loads(
        json.dumps(mutated["spacetime"]["sourceX3GridProject"])
    )
    source_x3_baseline = evaluate_identity(mutated)["sourceX3StartDxCellCenterConventionExact"]
    mutated["spacetime"]["sourceX3GridReference"]["startx3"] += (
        0.5 * mutated["spacetime"]["sourceX3GridReference"]["dx3"]
    )
    controls["source_x3_half_cell_origin_mismatch_detected"] = (
        source_x3_baseline
        and not evaluate_identity(mutated)["sourceX3StartDxCellCenterConventionExact"]
    )

    mutated = clone()
    mutated["spacetime"]["rendererOutputPhiGridReference"] = json.loads(
        json.dumps(mutated["spacetime"]["rendererOutputPhiGridProject"])
    )
    output_phi_baseline = evaluate_identity(mutated)["rendererOutputPhiNodeConventionExact"]
    mutated["spacetime"]["rendererOutputPhiGridReference"]["nodeConvention"] = (
        "phi_BL_j=2*pi*(j+0.5)/outputPhiBins"
    )
    controls["renderer_output_phi_node_mismatch_detected"] = (
        output_phi_baseline
        and not evaluate_identity(mutated)["rendererOutputPhiNodeConventionExact"]
    )

    mutated = clone()
    mutated["spacetime"]["nativeSnapshotQueryConventionReference"] = mutated[
        "spacetime"
    ]["nativeSnapshotQueryConventionProject"]
    mutated["spacetime"]["nativeSnapshotQueryConventionEqualityProven"] = True
    native_query_baseline = evaluate_identity(mutated)[
        "nativeSnapshotQueryConventionExact"
    ]
    mutated["spacetime"]["nativeSnapshotQueryConventionReference"] = (
        "native query with a half-cell azimuthal origin shift"
    )
    controls["native_snapshot_query_convention_mismatch_detected"] = (
        native_query_baseline
        and not evaluate_identity(mutated)["nativeSnapshotQueryConventionExact"]
    )

    mutated = clone()
    mutated["radiation"]["claimedCoefficientEquality"] = True
    controls["coefficient_false_equality_claim_ignored"] = not evaluate_identity(mutated)["emissivityAbsorptionFormulaConstantsExact"]

    mutated = clone()
    mutated["spacetime"]["claimedSampledPrimitiveIdentity"] = True
    controls["native_vs_resampled_false_equality_claim_ignored"] = not evaluate_identity(mutated)["sampledPrimitiveFieldRepresentationExact"]

    mutated = clone()
    mutated["terminals"]["claimedReferenceTerminalMapAvailable"] = True
    controls["missing_terminal_map_false_availability_claim_ignored"] = not evaluate_identity(mutated)["terminalClassificationAndMapExact"]

    mutated = clone()
    mutated["outputs"]["claimedProjectSourceMaskOrEmissionWeightedLocationAvailable"] = True
    mutated["outputs"]["claimedReferenceSourceMaskOrEmissionWeightedLocationAvailable"] = True
    controls["missing_source_location_false_availability_claim_ignored"] = not evaluate_identity(mutated)[
        "sourceMaskOrEmissionWeightedLocationExact"
    ]

    mutated = clone()
    mutated["plasma"]["electronDensityDefinitionReference"] = json.loads(
        json.dumps(mutated["plasma"]["electronDensityDefinitionProject"])
    )
    mutated["plasma"]["electronDensityDefinitionEqualityProven"] = True
    electron_density_baseline = evaluate_identity(mutated)["electronDensityDefinitionExact"]
    mutated["plasma"]["electronDensityDefinitionReference"]["protonMassG"] *= 1.000001
    controls["electron_density_definition_mismatch_detected"] = (
        electron_density_baseline
        and not evaluate_identity(mutated)["electronDensityDefinitionExact"]
    )

    external_checkpoint_mutations = descriptor["provenance"].get(
        "blacklightCheckpointMutationControlsEvidence", {}
    )
    checkpoint_control_map = {
        "checkpoint_endianness_mismatch_detected": (
            "blacklightCheckpointNativeABIExactEvidence",
            "blacklightCheckpointNativeABIExact",
        ),
        "checkpoint_source_hash_mismatch_detected": (
            "blacklightCheckpointSourceLedgerExactEvidence",
            "blacklightCheckpointSourceLedgerExact",
        ),
        "checkpoint_truncation_detected": (
            "blacklightCheckpointStrictFramingEvidence",
            "blacklightCheckpointStrictFraming",
        ),
        "checkpoint_trailing_bytes_detected": (
            "blacklightCheckpointStrictFramingEvidence",
            "blacklightCheckpointStrictFraming",
        ),
        "checkpoint_header_dimension_mismatch_detected": (
            "blacklightCheckpointStrictFramingEvidence",
            "blacklightCheckpointStrictFraming",
        ),
        "checkpoint_geodesic_sample_slot_mismatch_detected": (
            "blacklightCheckpointStrictFramingEvidence",
            "blacklightCheckpointStrictFraming",
        ),
        "checkpoint_invalid_bool_representation_detected": (
            "blacklightCheckpointStrictFramingEvidence",
            "blacklightCheckpointStrictFraming",
        ),
    }
    for control_name, (evidence_name, identity_name) in checkpoint_control_map.items():
        mutated = clone()
        baseline = evaluate_identity(mutated)[identity_name]
        mutated["provenance"][evidence_name] = False
        controls[control_name] = (
            baseline
            and isinstance(external_checkpoint_mutations, Mapping)
            and external_checkpoint_mutations.get(control_name) is True
            and not evaluate_identity(mutated)[identity_name]
        )
    return {"checks": controls, "passed": all(controls.values())}


def find_science_python() -> tuple[list[str], dict[str, Any]]:
    candidates: list[list[str]] = []
    configured = os.environ.get("BH_SCIENCE_PYTHON", "").strip()
    if configured:
        candidates.append([str(Path(configured).expanduser())])
    if Path("/usr/bin/arch").is_file() and Path("/usr/bin/python3").is_file():
        candidates.append(["/usr/bin/arch", "-arm64", "/usr/bin/python3"])
    candidates.extend(([sys.executable], [str(Path.home() / "opt/anaconda3/bin/python3")]))
    attempts: list[dict[str, Any]] = []
    for command in candidates:
        if not Path(command[0]).is_file():
            continue
        probe = subprocess.run(
            command + ["-c", "import h5py,numpy; print(h5py.__version__,numpy.__version__)"],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        attempts.append({"command": command, "returnCode": probe.returncode, "stdout": probe.stdout.strip(), "stderr": probe.stderr[-500:]})
        if probe.returncode == 0:
            return command, {"selected": command, "attempts": attempts}
    raise BenchmarkError("no Python runtime with h5py+numpy is available for the GRMHD builder")


def inspect_snapshot_x3_grid(snapshot: Path) -> dict[str, Any]:
    """Read and freeze the native HARM periodic x3 cell-center convention."""
    python, runtime = find_science_python()
    probe_source = r'''
import h5py
import json
import math
import sys

path = sys.argv[1]
with h5py.File(path, "r") as handle:
    def scalar(name):
        return handle[name][()].item()

    payload = {
        "n3": int(scalar("header/n3")),
        "headerStartx3": float(scalar("header/startx3")),
        "headerDx3": float(scalar("header/dx3")),
        "geomStartx3": float(scalar("header/geom/startx3")),
        "geomDx3": float(scalar("header/geom/dx3")),
        "primsShape": [int(value) for value in handle["prims"].shape],
    }
print(json.dumps(payload, sort_keys=True, allow_nan=False))
'''
    completed = subprocess.run(
        python + ["-c", probe_source, str(snapshot)],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
        timeout=30.0,
    )
    require(
        completed.returncode == 0,
        f"snapshot x3 metadata probe failed: {completed.stderr[-1000:]}",
    )
    try:
        raw = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise BenchmarkError("snapshot x3 metadata probe did not emit JSON") from exc
    n3 = int(raw["n3"])
    startx3 = float(raw["geomStartx3"])
    dx3 = float(raw["geomDx3"])
    require(n3 >= 2 and raw["primsShape"] == [288, 128, 128, 8], "snapshot x3 shape mismatch")
    require(
        close(float(raw["headerStartx3"]), startx3, rel=0.0, abs_=0.0)
        and close(float(raw["headerDx3"]), dx3, rel=0.0, abs_=0.0),
        "header and header/geom x3 metadata disagree",
    )
    require(math.isfinite(startx3) and math.isfinite(dx3) and dx3 > 0.0, "invalid snapshot x3 grid")
    span = float(n3) * dx3
    require(close(span, 2.0 * math.pi, rel=2.0e-15, abs_=0.0), "snapshot x3 grid is not one 2pi period")
    return {
        "coordinate": "spherical ingoing Kerr-Schild phi_KS=x3",
        "n3": n3,
        "startx3": startx3,
        "dx3": dx3,
        "periodicSpan": span,
        "cellCenterConvention": "x3_k=startx3+(k+0.5)*dx3 for k=0..n3-1",
        "periodicSeamConvention": "x3 is periodic modulo n3*dx3=2*pi from startx3",
        "firstCellCenter": startx3 + 0.5 * dx3,
        "lastCellCenter": startx3 + (float(n3) - 0.5) * dx3,
        "headerAndGeomMetadataBitExact": True,
        "primitiveShape": raw["primsShape"],
        "metadataDatasets": [
            "header/n3",
            "header/startx3",
            "header/dx3",
            "header/geom/startx3",
            "header/geom/dx3",
        ],
        "probeRuntime": runtime,
    }


def prepare_project_volume(
    *,
    out: Path,
    snapshot: Path,
    external: Mapping[str, Any],
    source_x3: Mapping[str, Any],
    nr: int,
    nphi: int,
    nz: int,
) -> tuple[Path, dict[str, Any]]:
    fixture = out / "project_fixture"
    fixture.mkdir()
    units = external["commonConfiguration"]["units"]
    rg_cm = float(units["blacklightLengthUnitCm"])
    mass_kg = rg_cm * C_CGS * C_CGS / G_CGS / 1000.0
    rho0 = float(units["rhoUnitGPerCm3"])
    python, runtime = find_science_python()
    command = python + [
        str(BUILDER),
        "--input", str(snapshot),
        "--vol0", str(fixture / "vol0.bin"),
        "--vol1", str(fixture / "vol1.bin"),
        "--meta", str(fixture / "meta.json"),
        "--nr", str(nr),
        "--nphi", str(nphi),
        "--nz", str(nz),
        "--r-max", "50",
        "--z-max", "20",
        "--native-3d", "on",
        "--primitive-vector-mode", "exact",
        "--source-fidelity-policy", "source-faithful",
        "--physical-units", "calibrated",
        "--black-hole-mass-kg", f"{mass_kg:.17g}",
        "--rho0-g-cm3", f"{rho0:.17g}",
        "--composition", "fully-ionized-h-he",
        "--hydrogen-mass-fraction", "1",
        "--electron-model", "eht-r-beta-v1",
        "--electron-r-low", "1",
        "--electron-r-high", "20",
    ]
    run = run_logged(command, log=out / "logs/project_volume_builder.log", timeout=300.0)
    require(run["returnCode"] == 0 and not run["timedOut"], "project volume builder failed")
    meta_path = fixture / "meta.json"
    require(meta_path.is_file(), "project volume metadata missing")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    physical = meta.get("physicalUnitsV1", {})
    mapping = meta.get("mapping", {}).get("azimuthTransform", {})
    closure = meta.get("mapping", {}).get("postInterpolationClosure", {})
    provenance = meta.get("volumeProvenanceV1", {})
    checks = {
        "dimensionsExact": [meta.get("r"), meta.get("phi"), meta.get("z")] == [nr, nphi, nz],
        "sourceFaithful": meta.get("sourceFidelity", {}).get("sourceFieldsFaithful") is True,
        "exactPrimitiveVectors": meta.get("primitiveVectorTransform", {}).get("resolved") == "exact-harm-utilde-ct-b",
        "calibratedDirectRho0": (
            physical.get("calibrated") is True
            and physical.get("inputs", {}).get("normalizationBasis") == "direct-density-scale"
            and close(float(physical.get("derived", {}).get("densityScaleGPerCm3", math.nan)), rho0)
            and close(float(physical.get("derived", {}).get("gravitationalRadiusCm", math.nan)), rg_cm)
            and close(float(physical.get("derived", {}).get("massUnitG", math.nan)), float(units["mUnitG"]))
        ),
        "exactEHTRBetaNoFloors": (
            physical.get("inputs", {}).get("electronClosure", {}).get("appliedModel") == "eht-r-beta-v1"
            and physical.get("inputs", {}).get("electronClosure", {}).get("floorsApplied") is False
            and physical.get("inputs", {}).get("electronClosure", {}).get("ceilingsApplied") is False
        ),
        "singleQueryKSToBLPhi": (
            mapping.get("schema") == "kerrSchildToBoyerLindquistAzimuthV1"
            and mapping.get("preResampledSourceAzimuth") is False
            and mapping.get("fastLightFrozenSnapshotPositionMapping") is True
        ),
        "sourceX3StartDxCellCentersExact": (
            mapping.get("sourcePhiGrid")
            == "HARM cell centers x3_k=startx3+(k+1/2)dx3"
            and close(
                numeric_or_nan(mapping.get("sourcePhiStartx3")),
                float(source_x3["startx3"]),
                rel=0.0,
                abs_=0.0,
            )
            and close(
                numeric_or_nan(mapping.get("sourcePhiDx3")),
                float(source_x3["dx3"]),
                rel=0.0,
                abs_=0.0,
            )
            and close(
                numeric_or_nan(mapping.get("sourcePhiSpan")),
                float(source_x3["periodicSpan"]),
            )
            and mapping.get("sourceCellCenterOffsetApplied") is True
            and mapping.get("sourceIndexQuery")
            == "(phi_BL_j+G(r_M)-(startx3+0.5*dx3))/dx3 modulo sourcePhiBins"
        ),
        "rendererOutputPhiNodesExact": (
            mapping.get("outputTextureAzimuth") == "Boyer-Lindquist phi_BL"
            and mapping.get("outputPhiGrid")
            == "renderer periodic nodes phi_BL_j=2*pi*j/outputPhiBins"
        ),
        "nativePrimitiveFirstPostInterpolationClosure": (
            closure.get("schema") == "nativeMKSPostInterpolationClosureV1"
            and closure.get("applied") is True
            and closure.get("validated") is True
            and closure.get("sameQueryCoordinatesAndWeightsForAllPrimitives") is True
            and closure.get("derivedFieldsInterpolated") is False
            and closure.get("metricAndJacobianReconstructedAtTarget") is True
            and closure.get("fourVelocityNormalizedAfterInterpolation") is True
            and closure.get("magneticFourVectorReconstructedAfterInterpolation") is True
            and closure.get("electronClosureAfterInterpolation") is True
            and closure.get("filteringApplied") is False
            and closure.get("contrastApplied") is False
            and closure.get("sourceCellCenterOffsetApplied") is True
            and closure.get("fullNativeFMKSSnapshotParityClaim") is False
            and closure.get("slowLightValidated") is False
            and re.fullmatch(r"[0-9a-f]{64}", str(closure.get("queryPlanSHA256", "")))
            is not None
        ),
        "closureSourceX3MetadataExact": (
            closure.get("sourcePhiCellCenters") == "x3_k=startx3+(k+1/2)dx3"
            and close(
                numeric_or_nan(closure.get("sourcePhiStartx3")),
                float(source_x3["startx3"]),
                rel=0.0,
                abs_=0.0,
            )
            and close(
                numeric_or_nan(closure.get("sourcePhiDx3")),
                float(source_x3["dx3"]),
                rel=0.0,
                abs_=0.0,
            )
        ),
        "fullNativeParityExplicitlyFalse": mapping.get("fullNativeFMKSSnapshotParityClaim") is False,
        "volumeHashesValid": (
            sha256_file(fixture / "vol0.bin") == provenance.get("vol0SHA256")
            and sha256_file(fixture / "vol1.bin") == provenance.get("vol1SHA256")
        ),
    }
    return fixture, {
        "runtime": runtime,
        "builderRun": run,
        "builderSHA256": sha256_file(BUILDER),
        "metadata": str(meta_path),
        "metadataSHA256": sha256_file(meta_path),
        "vol0SHA256": sha256_file(fixture / "vol0.bin"),
        "vol1SHA256": sha256_file(fixture / "vol1.bin"),
        "checks": checks,
        "allChecksPassed": all(checks.values()),
        "metadataPayload": meta,
        "projectMassKgChosenForExternalRg": mass_kg,
    }


def project_command(
    *,
    binary: Path,
    fixture: Path,
    metadata: Mapping[str, Any],
    camera: Mapping[str, Any],
    mass_kg: float,
    output: Path,
    max_steps: int,
    initial_step_m: float,
) -> list[str]:
    x, y, z = camera["projectCartesianPositionRs"]
    options = {
        "--width": str(camera["resolution"][0]),
        "--height": str(camera["resolution"][1]),
        "--preset": "fast",
        "--disk-mode": "grmhd",
        "--disk-vol0": str((fixture / "vol0.bin").resolve()),
        "--disk-vol1": str((fixture / "vol1.bin").resolve()),
        "--disk-meta": str((fixture / "meta.json").resolve()),
        "--disk-volume-r": str(metadata["r"]),
        "--disk-volume-phi": str(metadata["phi"]),
        "--disk-volume-z": str(metadata["z"]),
        "--bh-mass": f"{mass_kg:.17g}",
        "--metric": "kerr",
        "--spin": "0.5",
        "--camX": f"{x:.17g}",
        "--camY": f"{y:.17g}",
        "--camZ": f"{z:.17g}",
        "--fov": f"{float(camera['fullAngularFOVDegrees']):.17g}",
        "--roll": "0",
        "--observer-frame": "zamo",
        "--presentation-mode": "scientific",
        "--look": "linear",
        "--background": "off",
        "--visible-mode": "off",
        "--disk-polarized-rt": "off",
        "--photosphere-rho-threshold": "0",
        "--ray-bundle": "off",
        "--disk-precision-texture": "0",
        "--disk-precision-clouds": "off",
        "--disk-cloud-coverage": "0",
        "--disk-cloud-optical-depth": "0",
        "--disk-cloud-porosity": "0",
        "--disk-cloud-shadow-strength": "0",
        "--disk-grmhd-density-scale": "1",
        "--disk-grmhd-b-scale": "1",
        "--disk-grmhd-emission-scale": "1",
        "--disk-grmhd-absorption-scale": "1",
        "--disk-grmhd-vel-scale": "1",
        "--grmhd-transport-alpha-scale": "1",
        "--grmhd-branch-isolation": "off",
        "--grmhd-smooth-weight": "constant",
        "--grmhd-smooth-emission-scale": "1",
        "--grmhd-cloud-emission-scale": "1",
        "--disk-grmhd-debug": "off",
        "--nu-obs-hz": "2.3e11",
        "--maxSteps": str(max_steps),
        "--h": f"{initial_step_m:.17g}",
        "--grmhd-covariant-transfer": "on",
        "--output": str(output.resolve()),
    }
    command = [str(binary)]
    for key, value in options.items():
        command.extend((key, value))
    command.append("--debug")
    return command


def parse_failure_ledger(stderr: str) -> dict[str, Any] | None:
    header = re.search(
        r"expected=(\d+), terminalTotal=(\d+), accepted=(\d+), raysPerPixel=(\d+)",
        stderr,
    )
    if header is None:
        return None
    counts: dict[str, int] = {}
    aliases = {
        "unset": "unset",
        "invalid": "invalidState",
        "stepLimit": "stepLimit",
        "adaptiveReject": "adaptiveRejectLimit",
        "consistencyFailures": "consistencyFailures",
    }
    for raw, normalized in aliases.items():
        match = re.search(rf'"{re.escape(raw)}":\s*(\d+)', stderr)
        counts[normalized] = int(match.group(1)) if match else 0
    samples: list[dict[str, Any]] = []
    pattern = re.compile(
        r"\(x=(\d+),y=(\d+),status=(\d+),reason=([^,]+),f=([^,]+),"
        r"localNullBL=([^,]+),localNullKS=([^,]+),endpointNull=([^,]+),"
        r"rM=([^,]+),theta=([^,]+),h=([^,]+),"
        r"err=([^,]+),null=([^,]+),rejected=([^,]+),qT=([^,]+),Q=([^,]+),accepted=([^\)]+)\)"
    )
    seen_sample_payloads: set[tuple[str, ...]] = set()
    for match in pattern.finditer(stderr):
        raw_sample = tuple(match.groups())
        if raw_sample in seen_sample_payloads:
            continue
        seen_sample_payloads.add(raw_sample)
        samples.append(
            {
                "x": int(match.group(1)),
                "y": int(match.group(2)),
                "status": int(match.group(3)),
                "firstFailureReason": int(float(match.group(4))),
                "failureAffineFraction": float(match.group(5)),
                "failureLocalScaledNullBL": float(match.group(6)),
                "failureLocalScaledNullKS": float(match.group(7)),
                "failureEndpointScaledNull": float(match.group(8)),
                "rM": float(match.group(9)),
                "theta": float(match.group(10)),
                "h": float(match.group(11)),
                "embeddedError": float(match.group(12)),
                "scaledNull": float(match.group(13)),
                "rejectedSteps": float(match.group(14)),
                "qT": float(match.group(15)),
                "carterQ": float(match.group(16)),
                "acceptedSteps": float(match.group(17)),
            }
        )
    return {
        "expectedRays": int(header.group(1)),
        "terminalTotal": int(header.group(2)),
        "acceptedPhysicalTerminals": int(header.group(3)),
        "raysPerPixel": int(header.group(4)),
        "failureCounts": counts,
        "sampleCount": len(samples),
        "failedRaySamples": samples,
    }


def collision_summary(path: Path, width: int, height: int) -> dict[str, Any]:
    payload = path.read_bytes()
    require(len(payload) == width * height * COLLISION64.size, "CollisionInfo64 byte count mismatch")
    counts = {name: 0 for name in TERMINALS}
    unknown = 0
    hit_count = 0
    intensities: list[float] = []
    for row in COLLISION64.iter_unpack(payload):
        hit = int(row[0])
        terminal = int(row[3])
        if 0 <= terminal < len(TERMINALS):
            counts[TERMINALS[terminal]] += 1
        else:
            unknown += 1
        intensity = float(row[7]) if hit else 0.0
        hit_count += int(hit != 0)
        intensities.append(intensity)
    finite_nonnegative = all(math.isfinite(value) and value >= 0.0 for value in intensities)
    packed = struct.pack(f"<{len(intensities)}d", *intensities)
    return {
        "path": str(path),
        "pathSHA256": sha256_file(path),
        "recordCount": width * height,
        "terminalCounts": counts,
        "unknownTerminalCount": unknown,
        "hitCount": hit_count,
        "intensityUnits": "erg s^-1 cm^-2 Hz^-1 sr^-1",
        "intensityFiniteNonnegative": finite_nonnegative,
        "intensitySum": math.fsum(intensities),
        "intensityMaximum": max(intensities, default=0.0),
        "intensityArrayBinary64SHA256": sha256_bytes(packed),
    }


def run_project_probe(
    *,
    out: Path,
    binary: Path,
    fixture: Path,
    fixture_info: Mapping[str, Any],
    camera: Mapping[str, Any],
    max_steps: int,
    initial_step_m: float,
    timeout: float,
    repeat_count: int,
) -> dict[str, Any]:
    metadata = fixture_info["metadataPayload"]
    runs: list[dict[str, Any]] = []
    signatures: list[str] = []
    for index in range(1, repeat_count + 1):
        output = out / "project_runs" / f"project_r{index}.bin"
        output.parent.mkdir(parents=True, exist_ok=True)
        command = project_command(
            binary=binary,
            fixture=fixture,
            metadata=metadata,
            camera=camera,
            mass_kg=float(fixture_info["projectMassKgChosenForExternalRg"]),
            output=output,
            max_steps=max_steps,
            initial_step_m=initial_step_m,
        )
        run = run_logged(command, log=out / "logs" / f"project_r{index}.log", timeout=timeout)
        metadata_path = Path(str(output) + ".json")
        summary = collision_summary(output, int(camera["resolution"][0]), int(camera["resolution"][1])) if output.is_file() else None
        failure = parse_failure_ledger(run["stderr"])
        # The output filename is deliberately repeat-specific and is not a
        # numerical outcome.  Keep it in the human-facing record, but remove
        # it from the repeat signature so byte-identical collisions and
        # terminal ledgers produce the same canonical hash.
        signature_summary = (
            {key: value for key, value in summary.items() if key != "path"}
            if summary is not None
            else None
        )
        signature_payload = {
            "returnCode": run["returnCode"],
            "timedOut": run["timedOut"],
            "failureLedger": failure,
            "collisionSummary": signature_summary,
        }
        signatures.append(canonical_sha256(signature_payload))
        run.update(
            {
                "stdoutSHA256": sha256_bytes(run.pop("stdout").encode("utf-8")),
                "stderrSHA256": sha256_bytes(run["stderr"].encode("utf-8")),
                "stderrTail": run.pop("stderr")[-5000:],
                "outputExists": output.is_file(),
                "metadataExists": metadata_path.is_file(),
                "collisionSummary": summary,
                "failureLedger": failure,
                "numericOutcomeSHA256": signatures[-1],
            }
        )
        if metadata_path.is_file():
            run["metadata"] = str(metadata_path)
            run["metadataSHA256"] = sha256_file(metadata_path)
        runs.append(run)
    return {
        "classification": "non-comparable production diagnostic; never promotion-scored when identity contract fails",
        "maxSteps": max_steps,
        "initialStepM": initial_step_m,
        "repeatCount": repeat_count,
        "runs": runs,
        "numericOutcomeRepeatExact": len(set(signatures)) == 1,
        "allRunsSucceeded": all(run["returnCode"] == 0 and run["outputExists"] for run in runs),
        "allRunsFailClosedWithoutOutput": all(run["returnCode"] != 0 and not run["outputExists"] for run in runs),
    }


def artifact_manifest(out: Path, exclusions: Iterable[str]) -> dict[str, Any]:
    excluded = set(exclusions)
    files: list[dict[str, Any]] = []
    for path in sorted(item for item in out.rglob("*") if item.is_file()):
        relative = path.relative_to(out).as_posix()
        if relative in excluded:
            continue
        files.append({"path": relative, "sizeBytes": path.stat().st_size, "sha256": sha256_file(path)})
    return {"root": str(out), "fileCount": len(files), "files": files}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, default=DEFAULT_SNAPSHOT)
    parser.add_argument("--external-report", type=Path, default=DEFAULT_EXTERNAL_REPORT)
    parser.add_argument("--external-manifest", type=Path, default=DEFAULT_EXTERNAL_MANIFEST)
    parser.add_argument("--run-production-probe", action="store_true")
    parser.add_argument("--volume-nr", type=int, default=48)
    parser.add_argument("--volume-nphi", type=int, default=64)
    parser.add_argument("--volume-nz", type=int, default=48)
    parser.add_argument("--max-steps", type=int, default=40000)
    parser.add_argument("--initial-step-m", type=float, default=0.025)
    parser.add_argument("--repeat-count", type=int, default=2)
    parser.add_argument("--render-timeout", type=float, default=240.0)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    out = reset_private_tmp(args.out)
    started = utc_now()
    require(POLICY.is_file(), f"comparator policy missing: {POLICY}")
    policy = json.loads(POLICY.read_text(encoding="utf-8"))
    require(policy.get("schema") == "blackhole-external-grrt-comparator-contract-v1", "policy schema mismatch")
    snapshot = args.snapshot.expanduser().resolve()
    require(snapshot.is_file(), f"snapshot missing: {snapshot}")
    snapshot_hash = sha256_file(snapshot)
    require(snapshot_hash == EXPECTED_SNAPSHOT_SHA256, f"snapshot SHA-256 mismatch: {snapshot_hash}")
    require(snapshot.stat().st_size == EXPECTED_SNAPSHOT_BYTES, "snapshot byte count mismatch")

    source_before = repository_state(out, "before")
    product_before = product_state(args.binary)
    external_package = verify_external_package(args.external_report, args.external_manifest)
    external = external_package["report"]
    source_x3 = inspect_snapshot_x3_grid(snapshot)
    camera = camera_contract(external)

    descriptors = {
        reference: descriptor_for_reference(
            reference,
            external=external,
            camera=camera,
            product=product_before,
            source_x3=source_x3,
        )
        for reference in ("ipole", "blacklight")
    }
    identity = {reference: evaluate_identity(descriptor) for reference, descriptor in descriptors.items()}
    mutations = {reference: mutation_controls(descriptor) for reference, descriptor in descriptors.items()}
    policy_identity_checks = policy.get("identityGateChecks")
    policy_mutation_checks = policy.get("mutationControlChecks")
    require(
        isinstance(policy_identity_checks, list)
        and policy_identity_checks == sorted(set(policy_identity_checks)),
        "policy identity-gate list must be unique and sorted",
    )
    require(
        isinstance(policy_mutation_checks, list)
        and policy_mutation_checks == sorted(set(policy_mutation_checks)),
        "policy mutation-control list must be unique and sorted",
    )
    for reference in descriptors:
        require(
            set(identity[reference]) == set(policy_identity_checks),
            f"policy/implementation identity-gate mismatch for {reference}",
        )
        require(
            set(mutations[reference]["checks"]) == set(policy_mutation_checks),
            f"policy/implementation mutation-control mismatch for {reference}",
        )
    eligibility = {reference: all(checks.values()) for reference, checks in identity.items()}

    # This instance is written before either preprocessing or project tracing.
    # Its hash is retained in the final report so failed comparisons cannot be
    # rescued by editing the contract after seeing project output.
    predeclared = {
        "schema": "blackhole-project-external-grrt-predeclared-instance-v1",
        "generatedAtUTC": utc_now(),
        "policy": {"path": str(POLICY), "sha256": sha256_file(POLICY), "payload": policy},
        "scope": "public evolved Illinois/KHARMA SANE a=+0.5, pristine IPOLE and pristine Blacklight, project production RT-COV-1b",
        "snapshot": {
            "path": str(snapshot),
            "bytes": snapshot.stat().st_size,
            "sha256": snapshot_hash,
            "sourceX3Grid": source_x3,
        },
        "project": {"repository": source_before, "product": product_before},
        "externalPackage": {key: value for key, value in external_package.items() if key != "report"},
        "externalExecution": {
            "executedByThisComparatorProcess": False,
            "verifiedExistingPristineExecutionPackage": True,
            "packageGeneratedAtUTC": external["generatedAtUTC"],
            "repeatNumericPayloadExactly": external["determinism"],
        },
        "externalCodePins": external["codePins"],
        "camera": camera,
        "descriptors": descriptors,
        "identityChecksBeforeProjectOutput": identity,
        "promotionEligibleBeforeProjectOutput": eligibility,
        "numericScoringAuthorized": any(eligibility.values()),
        "thresholdsIfAndOnlyIfIdentityPasses": {
            "intensityNMSEMaximum": 0.02,
            "opticalDepthNMSEMaximum": 0.02,
            "integratedFluxDensityRelativeDifferenceMaximum": 0.01,
            "terminalMap": "exact outside a separately predeclared separatrix uncertainty band",
            "sourceMask": "exact categorical support before continuous image scoring",
        },
        "forbiddenAdjustments": [
            "image rotation/reflection search",
            "post-hoc intensity or flux normalization",
            "substitution of patched external coefficient code for pristine-code evidence",
            "calling native FMKS and finite cylindrical pre-resampling the same sampled plasma",
            "scoring Dexter against Leung+ as coefficient equality",
        ],
        "productionProbe": {
            "requested": bool(args.run_production_probe),
            "classification": "diagnostic-only because promotionEligibleBeforeProjectOutput is false",
            "volumeGrid": [args.volume_nr, args.volume_nphi, args.volume_nz],
            "volumeDomain": {"rMaxRs": 50.0, "zMaxRs": 20.0},
            "maxSteps": args.max_steps,
            "initialStepM": args.initial_step_m,
            "repeatCount": args.repeat_count,
        },
        "mutationControlsBeforeProjectOutput": mutations,
    }
    predeclared_path = out / "predeclared_comparator_contract.json"
    write_json(predeclared_path, predeclared)
    predeclared_hash = sha256_file(predeclared_path)

    fixture_info: dict[str, Any] | None = None
    production_probe: dict[str, Any] | None = None
    if args.run_production_probe:
        fixture, fixture_info = prepare_project_volume(
            out=out,
            snapshot=snapshot,
            external=external,
            source_x3=source_x3,
            nr=args.volume_nr,
            nphi=args.volume_nphi,
            nz=args.volume_nz,
        )
        production_probe = run_project_probe(
            out=out,
            binary=Path(product_before["binary"]),
            fixture=fixture,
            fixture_info=fixture_info,
            camera=camera,
            max_steps=args.max_steps,
            initial_step_m=args.initial_step_m,
            timeout=args.render_timeout,
            repeat_count=args.repeat_count,
        )

    source_after = repository_state(out, "after")
    product_after = product_state(args.binary)
    repository_stable = (
        source_before["head"] == source_after["head"]
        and source_before["statusSHA256"] == source_after["statusSHA256"]
        and source_before["dirtyPatchSHA256"] == source_after["dirtyPatchSHA256"]
        and source_before["untrackedSourceAggregateSHA256"] == source_after["untrackedSourceAggregateSHA256"]
        and source_before["rendererSources"]["aggregateSHA256"] == source_after["rendererSources"]["aggregateSHA256"]
    )
    product_stable = all(
        product_before[key] == product_after[key]
        for key in ("binarySHA256", "metallibSHA256", "pairManifestSHA256")
    )
    mutation_pass = all(item["passed"] for item in mutations.values())
    predeclared_unchanged = predeclared_path.is_file() and sha256_file(predeclared_path) == predeclared_hash
    identity_failures = {
        reference: [name for name, passed in checks.items() if not passed]
        for reference, checks in identity.items()
    }

    project_success = bool(production_probe and production_probe["allRunsSucceeded"])
    project_fail_closed = bool(production_probe and production_probe["allRunsFailClosedWithoutOutput"])
    numeric_scoring_executed = False
    harness_integrity = all(
        (
            external_package["allArtifactHashesVerified"],
            product_before["safePreciseTripletSelfConsistent"],
            product_before["buildContractValid"],
            repository_stable,
            product_stable,
            mutation_pass,
            predeclared_unchanged,
            fixture_info is None or bool(fixture_info["allChecksPassed"]),
        )
    )
    blockers = sorted(
        {
            "IPOLE pristine scalar lane is Leung+-effective, while production RT-COV-1b is strict-domain Dexter",
            "the project/reference black-hole mass parameters are not exported in one constants-bound physical unit contract even though r_g is matched",
            "project n_e=rho/m_p differs from pristine IPOLE n_e=rho/(m_p+m_e) and pinned constants also differ",
            "the external package declares local electron/plasma scalars non-bit-identical, so equal R_low/R_high labels are not an equal closure field",
            "project samples a finite cylindrical R-phi_BL-z interpolation/crop, not the native FMKS primitive grid used externally",
            "the immutable external package does not attest its HARM x3 start/dx/cell-center interpolation semantics",
            "project phi_BL texture nodes and reference native-coordinate ray sampling are not one identical output-phi grid contract",
            "exact camera tetrad and image-axis component equality are not exported across all codes",
            "exact per-pixel projection rays are not exported across all codes, and pristine IPOLE applies a horizontal -0.01/nx pixel offset",
            "the external package has no categorical terminal map matching CollisionInfo64",
            "the scored project run does not export optical depth, a common source mask/location, pixel solid angle, and absolute Jy under one common contract",
            *(
                []
                if all(
                    checks["pristineReferenceSourceAndBinaryAttested"]
                    for checks in identity.values()
                )
                else [
                    "one or more pinned external executables lack verified "
                    "source-to-identical-binary build attestation"
                ]
            ),
            *(
                ["project production probe did not complete a 256/256 physical terminal ledger"]
                if args.run_production_probe and not project_success
                else []
            ),
            *(
                ["renderer product pair is stale relative to the current renderer source aggregate"]
                if not product_before["sourceAggregateMatchesCurrentRendererSources"]
                else []
            ),
        }
    )
    report = {
        "schema": "blackhole-project-external-grrt-promotion-report-v1",
        "generatedAtUTC": utc_now(),
        "status": "FAIL-PROMOTION" if harness_integrity else "FAIL-HARNESS-INTEGRITY",
        "harnessExecutionPassed": harness_integrity,
        "scientificPromotion": False,
        "independentCoefficientValidationPassed": False,
        "externalEvolvedSnapshotEquality": False,
        "absoluteFluxClaimAllowed": False,
        "predeclaredContract": {"path": str(predeclared_path), "sha256": predeclared_hash, "unchanged": predeclared_unchanged},
        "projectSource": {"before": source_before, "after": source_after, "stableDuringRun": repository_stable},
        "projectProduct": {"before": product_before, "after": product_after, "stableDuringRun": product_stable},
        "externalPackage": {key: value for key, value in external_package.items() if key != "report"},
        "externalExecution": {
            "executedByThisComparatorProcess": False,
            "verifiedExistingPristineExecutionPackage": True,
            "packageGeneratedAtUTC": external["generatedAtUTC"],
            "repeatNumericPayloadExactly": external["determinism"],
            "interpretation": (
                "the comparator hash-verifies a completed pristine external package; it does "
                "not silently rerun or patch either reference executable"
            ),
        },
        "externalPriorResult": {
            "status": external["status"],
            "scientificPromotion": external["scientificPromotion"],
            "ipoleVsBlacklightIntensity": external["scalarDiagnostics"]["intensityComparison"],
            "ipoleVsBlacklightOpticalDepth": external["scalarDiagnostics"]["tauComparison"],
            "ipoleVsBlacklightFlux": external["scalarDiagnostics"]["fluxComparison"],
            "classification": "pristine external-code diagnostic only; not project equality",
        },
        "identityChecks": identity,
        "identityFailures": identity_failures,
        "promotionEligibleBeforeProjectOutput": eligibility,
        "numericScoring": {
            "authorized": any(eligibility.values()),
            "executed": numeric_scoring_executed,
            "reason": "identity contract failed before project output; image/flux/tau numbers are intentionally not compared",
        },
        "mutationControls": mutations,
        "projectFixture": fixture_info,
        "projectProductionProbe": production_probe,
        "projectProbeOutcome": {
            "requested": bool(args.run_production_probe),
            "productionCompleted": project_success,
            "failedClosedWithoutOutput": project_fail_closed,
            "classification": "execution evidence only; never a reference equality score",
        },
        "blockers": blockers,
        "nextValidComparator": {
            "minimum": "pristine independent code configured with the exact production Dexter scalar coefficient, n_e definition, local domain policy, boundary condition, and terminal outputs",
            "sourceRepresentation": "either both consume native FMKS primitives or both consume one checksum-identical frozen resampled volume with independently verified interpolation semantics",
            "sourceAzimuth": "export and compare HARM startx3, dx3, cell-center offset, periodic seam, KS-to-BL query, and output phi-node convention without a fitted half-cell phase",
            "camera": "export and compare every tetrad and pixel-center ray before radiative scoring",
            "outputs": "raw I_nu, tau, terminal class, source mask/location, per-pixel solid angle, and Jy in all implementations",
            "convergence": "at least three spatial and integrator levels before applying the frozen thresholds",
        },
        "timing": {"startedUTC": started, "endedUTC": utc_now()},
    }
    report_path = out / "project_external_grrt_promotion_report.json"
    write_json(report_path, report)
    manifest_path = out / "artifact_manifest.json"
    write_json(
        manifest_path,
        artifact_manifest(out, {"artifact_manifest.json", "final_manifest.json"}),
    )
    write_json(out / "final_manifest.json", artifact_manifest(out, {"final_manifest.json"}))
    print(
        json.dumps(
            {
                "status": report["status"],
                "harnessExecutionPassed": report["harnessExecutionPassed"],
                "scientificPromotion": False,
                "projectProductionCompleted": project_success,
                "projectFailedClosedWithoutOutput": project_fail_closed,
                "numericScoringExecuted": False,
                "report": str(report_path),
                "reportSHA256": sha256_file(report_path),
                "predeclaredContractSHA256": predeclared_hash,
                "artifactManifest": str(manifest_path),
                "artifactManifestSHA256": sha256_file(manifest_path),
                "finalManifestSHA256": sha256_file(out / "final_manifest.json"),
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0 if harness_integrity else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (BenchmarkError, OSError, ValueError, json.JSONDecodeError) as error:
        print(f"FAIL-HARNESS: {error}", file=sys.stderr)
        raise SystemExit(2)
