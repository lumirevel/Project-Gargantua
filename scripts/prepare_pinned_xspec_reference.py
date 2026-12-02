#!/usr/bin/env python3
"""Prepare the exact HEASARC XSPEC/KERRBB reference used by benchmarks.

Only the 48 MB KERRBB table is downloaded from the official per-model data
directory.  The multi-gigabyte all-model ``xspec-data`` package is neither
needed nor installed.  XSPEC is installed at a fixed prefix because Conda
relocates Mach-O load paths and the benchmark pins the resulting executables.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any


DEFAULT_PREFIX = Path("/private/tmp/xspec-heasarc-env")
DEFAULT_MAMBA_ROOT = Path.home() / "Library/Caches/BlackholeReference/mamba-root"
DEFAULT_MICROMAMBA = (
    Path.home()
    / "Library/Caches/BlackholeReference/tools/micromamba/bin/micromamba"
)
HEASARC_CHANNEL = "https://heasarc.gsfc.nasa.gov/FTP/software/conda/"
CONDA_FORGE_CHANNEL = "conda-forge"
XSPEC_SPEC = "xspec=12.15.1=h60d57d3_1"
KERRBB_URL = (
    "https://heasarc.gsfc.nasa.gov/FTP/software/xspec/"
    "spectral/modelData/kerrbb.fits"
)
EXPECTED_HASHES = {
    "xspec": "c540f0d6be410b94dfaafd7a85734ccef036bac70563c146617dd6bc61cdf80e",
    "kerrbb.fits": "4e80001e7f1866592e267ad3a16546f0d2b34ab7d799467249015c2e14b7d799",
    "libXSFunctions.dylib": "2f2fc496718c6a629826bedb86f7f11c72cc93229843545abd61412ae34e81b6",
}

# These are the relocated, executable PyXspec/XSPEC core bytes from the exact
# ``xspec=12.15.1=h60d57d3_1`` package at DEFAULT_PREFIX.  Pinning only the
# command-line executable, model table, and one model library is insufficient:
# the benchmark imports PyXspec and executes through this dependency closure.
EXPECTED_CORE_HASHES = {
    "python3.12": "a63ea2811a357e0d290ce375dad55d32aef9d275ac66de7f2f87d0d8c56dd8e9",
    "lib_pyXspec.dylib": "d314e78e6a4d1617e4962d8b443a38c97b1cb4d7e7add71c8e39d72f3565dee9",
    "libCCfits_2.7.dylib": "1517c8bf31520c471e63a618d0fd19367c8b47a41b5a0d9943ffd573a145569f",
    "libMinuit2.dylib": "ecb2ddb5d070eca4bb455b87c8ac02ee5174f4b87a55405db6184bf29cb7483d",
    "libXS.dylib": "fed2ad8a3d6f94edd881dac44dbb9a5d63a12f2aa7e50bfed1db9e13fff9e461",
    "libXSFit.dylib": "89b8663d741a9d9458ae68d9971a52864e868085924bd4dcbb236cf99e26c7f6",
    "libXSFunctions.dylib": "2f2fc496718c6a629826bedb86f7f11c72cc93229843545abd61412ae34e81b6",
    "libXSMinuit.dylib": "8217ddca9449741f7db53a56628acb9608fff69e791f5b4086ac7f77e3e1dba0",
    "libXSModel.dylib": "041a2bc0629a3d8effa1c3a54336d7709fd919c70de66d2193bd2a05cac6e598",
    "libXSPlot.dylib": "e90f0f473a36e559613a4733acabf706d9fdc7488ba6e96f77b030d46328c9ea",
    "libXSStat.dylib": "f6d612615778d9baaec85c10203b129d0dee4037ef1e1caaad3beef0c6b40a7a",
    "libXSUser.dylib": "80024e981020e8a43c9869ef427d6897d8c614cd42a019e5dc0f6a6e616c4cb8",
    "libXSUtil.dylib": "02f6510065835c61e963896065630b590bdd7d331b56c5323fa89aeb95870186",
    "libape_2.9.dylib": "640dd6fa43166f712c4d00bdd8ead93fc756bd62ecf7e26d086cc5a83ce1f54d",
    "libcfitsio.10.dylib": "5cf435376ff623491877ae23eeda16e0098619214256b60fc4fa50a9ef8acd69",
    "libhdsp_6.36.dylib": "a0310168bdb6d33ee3745a7d83ab8c01165c13e769fe7dbcee77d247529e4c92",
    "libhdutils_6.36.dylib": "78a9bf8376105256125ee8433283aec0f212db29cac94f8c4a4caa983b2cd405",
    "libwcs.8.3.dylib": "7732767d564b26cf346075ebad05f6851522c2d89454e236124033278d833a50",
    "libxsmix.dylib": "268d3b82c618ba69c16bc32354a1f5d2c2c706890bce90fea5ad801f985157a9",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def json_sha256(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def atomic_download(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(f"{destination.name}.partial-{os.getpid()}")
    try:
        with urllib.request.urlopen(url, timeout=120) as response, partial.open("wb") as output:
            shutil.copyfileobj(response, output, length=1024 * 1024)
        os.replace(partial, destination)
    finally:
        partial.unlink(missing_ok=True)


def xspec_paths(prefix: Path) -> dict[str, Path]:
    headas = prefix / "heasoft"
    return {
        "python": prefix / "bin/python",
        "xspec": headas / "bin/xspec",
        "kerrbb.fits": headas / "spectral/modelData/kerrbb.fits",
        "libXSFunctions.dylib": headas / "lib/libXSFunctions.dylib",
        "help": headas / "spectral/help/html/XSmodelKerrbb.html",
        "xspecMetadata": prefix / "conda-meta/xspec-12.15.1-h60d57d3_1.json",
    }


def xspec_core_paths(prefix: Path) -> dict[str, Path]:
    headas = prefix / "heasoft"
    lib = headas / "lib"
    paths = {
        "python3.12": prefix / "bin/python3.12",
        "lib_pyXspec.dylib": lib / "python/xspec/lib_pyXspec.dylib",
    }
    for name in EXPECTED_CORE_HASHES:
        if name not in paths:
            paths[name] = lib / name
    return paths


def conda_package_manifest(prefix: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for path in sorted((prefix / "conda-meta").glob("*.json")):
        metadata = json.loads(path.read_text(encoding="utf-8"))
        rows.append(
            {
                "name": metadata.get("name"),
                "version": metadata.get("version"),
                "build": metadata.get("build"),
                "buildNumber": metadata.get("build_number"),
                "subdir": metadata.get("subdir"),
                "channel": metadata.get("channel"),
                "url": metadata.get("url"),
                "packageSHA256": metadata.get("sha256"),
                "metadataSHA256": sha256(path),
            }
        )
    if not rows:
        raise RuntimeError("Conda package metadata is missing from the XSPEC prefix")
    return rows


def host_report(core_paths: dict[str, Path]) -> dict[str, Any]:
    file_rows: dict[str, str] = {}
    for name, path in core_paths.items():
        probe = run_checked(["/usr/bin/file", str(path)]).stdout.strip()
        if "arm64" not in probe:
            raise RuntimeError(f"{name} is not an arm64 executable artifact: {probe}")
        file_rows[name] = probe
    pyxspec = core_paths["lib_pyXspec.dylib"]
    linked = run_checked(["/usr/bin/otool", "-L", str(pyxspec)]).stdout
    sw_vers = run_checked(["/usr/bin/sw_vers"]).stdout.strip()
    return {
        "machine": platform.machine(),
        "platform": platform.platform(),
        "pythonVersion": platform.python_version(),
        "swVers": sw_vers,
        "fileIdentity": file_rows,
        "pyXspecLinkedLibraries": linked.splitlines(),
    }


def xspec_environment(prefix: Path) -> dict[str, str]:
    headas = prefix / "heasoft"
    env = os.environ.copy()
    env.update(
        {
            "HEADAS": str(headas),
            "PATH": f"{headas / 'bin'}:{prefix / 'bin'}:{env.get('PATH', '')}",
            "PYTHONPATH": f"{headas / 'lib/python'}:{env.get('PYTHONPATH', '')}",
            "DYLD_LIBRARY_PATH": f"{headas / 'lib'}:{prefix / 'lib'}:{env.get('DYLD_LIBRARY_PATH', '')}",
            "LD_LIBRARY_PATH": str(headas / "lib"),
            "LHEA_HELP": str(headas / "help"),
            "PGPLOT_FONT": str(headas / "lib/grfont.dat"),
            "PGPLOT_RGB": str(headas / "lib/rgb.txt"),
            "PFILES": f"{Path.home() / 'pfiles'};{headas / 'syspfiles'}",
        }
    )
    return env


def resolve_micromamba(value: str) -> Path:
    candidates = [
        Path(value).expanduser() if value else None,
        Path(os.environ["BH_MICROMAMBA"]).expanduser()
        if os.environ.get("BH_MICROMAMBA")
        else None,
        DEFAULT_MICROMAMBA,
        Path(shutil.which("micromamba")) if shutil.which("micromamba") else None,
    ]
    for candidate in candidates:
        if candidate is not None and candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate.resolve()
    raise SystemExit(
        "micromamba is required to prepare the pinned XSPEC reference. "
        "Install it outside the repository or set BH_MICROMAMBA; see the official "
        "HEASARC Conda instructions."
    )


def run_checked(command: list[str], *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(command, text=True, capture_output=True, env=env)
    if completed.returncode != 0:
        raise RuntimeError(
            f"command failed ({completed.returncode}): {' '.join(command)}\n"
            f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
        )
    return completed


def prepare(prefix: Path, micromamba: Path, mamba_root: Path) -> dict[str, Any]:
    if prefix.resolve() != DEFAULT_PREFIX.resolve():
        raise SystemExit(
            f"the executable hashes are relocation-bound to {DEFAULT_PREFIX}; "
            "a different --prefix cannot satisfy this evidence contract"
        )
    mamba_env = os.environ.copy()
    mamba_env["MAMBA_ROOT_PREFIX"] = str(mamba_root)
    verb = "install" if (prefix / "conda-meta/history").is_file() else "create"
    install_command = [
        str(micromamba),
        verb,
        "-y",
        "-p",
        str(prefix),
        "--override-channels",
        "-c",
        HEASARC_CHANNEL,
        "-c",
        CONDA_FORGE_CHANNEL,
        "python=3.12",
        XSPEC_SPEC,
    ]
    run_checked(install_command, env=mamba_env)

    paths = xspec_paths(prefix)
    model = paths["kerrbb.fits"]
    if not model.is_file() or sha256(model) != EXPECTED_HASHES["kerrbb.fits"]:
        atomic_download(KERRBB_URL, model)

    missing = [name for name, path in paths.items() if not path.is_file()]
    if missing:
        raise RuntimeError(f"prepared XSPEC environment is incomplete: {missing}")
    actual_hashes = {
        name: sha256(paths[name])
        for name in ("xspec", "kerrbb.fits", "libXSFunctions.dylib")
    }
    if actual_hashes != EXPECTED_HASHES:
        raise RuntimeError(
            f"relocated XSPEC/KERRBB hashes differ: {actual_hashes} != {EXPECTED_HASHES}"
        )
    core_paths = xspec_core_paths(prefix)
    missing_core = [name for name, path in core_paths.items() if not path.is_file()]
    if missing_core:
        raise RuntimeError(f"PyXspec/XSPEC core artifacts are incomplete: {missing_core}")
    actual_core_hashes = {name: sha256(path) for name, path in core_paths.items()}
    if actual_core_hashes != EXPECTED_CORE_HASHES:
        raise RuntimeError(
            "relocated PyXspec/XSPEC core hashes differ: "
            f"{actual_core_hashes} != {EXPECTED_CORE_HASHES}"
        )
    version_probe = run_checked(
        [
            str(paths["python"]),
            "-c",
            "from xspec import Xset; print(Xset.version[1])",
        ],
        env=xspec_environment(prefix),
    )
    version = version_probe.stdout.strip().splitlines()[-1]
    if version != "12.15.1":
        raise RuntimeError(f"PyXspec reports {version}, expected 12.15.1")
    package_metadata = json.loads(paths["xspecMetadata"].read_text(encoding="utf-8"))
    packages = conda_package_manifest(prefix)
    package_names = {str(row["name"]) for row in packages}
    all_model_data_installed = "xspec-data" in package_names
    if all_model_data_installed:
        raise RuntimeError(
            "xspec-data is installed despite the per-model KERRBB-only evidence contract"
        )
    compiler_runtime = [
        row for row in packages if row["name"] in {"libgcc", "libgfortran5", "libcxx"}
    ]
    return {
        "schema": "pinned-xspec-kerrbb-reference-environment-v1",
        "passed": True,
        "prefix": str(prefix),
        "xspecVersion": version,
        "xspecPackage": {
            "name": package_metadata.get("name"),
            "version": package_metadata.get("version"),
            "build": package_metadata.get("build"),
            "channel": package_metadata.get("channel"),
            "metadataSHA256": sha256(paths["xspecMetadata"]),
        },
        "hashes": actual_hashes,
        "pyXspecCoreHashes": actual_core_hashes,
        "expectedPyXspecCoreHashes": EXPECTED_CORE_HASHES,
        "kerrbbURL": KERRBB_URL,
        "allModelDataPackageInstalled": all_model_data_installed,
        "allModelDataPackageAbsenceVerified": not all_model_data_installed,
        "condaPackageManifest": packages,
        "condaPackageManifestSHA256": json_sha256(packages),
        "compiler": {
            "binaryPackageBuildCompilerIdentityDisclosed": False,
            "runtimePackages": compiler_runtime,
            "limitation": (
                "The HEASARC binary package does not disclose a complete compiler "
                "invocation; exact relocated core bytes and compiler runtimes are pinned."
            ),
        },
        "host": host_report(core_paths),
        "installCommand": install_command,
        "mambaRootPrefix": str(mamba_root),
        "micromamba": {
            "path": str(micromamba),
            "version": run_checked([str(micromamba), "--version"]).stdout.strip(),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", default=str(DEFAULT_PREFIX))
    parser.add_argument("--micromamba", default="")
    parser.add_argument("--mamba-root", default=str(DEFAULT_MAMBA_ROOT))
    parser.add_argument(
        "--out", default="/private/tmp/bh_xspec_reference_environment.json"
    )
    args = parser.parse_args()
    report = prepare(
        Path(args.prefix).expanduser(),
        resolve_micromamba(args.micromamba),
        Path(args.mamba_root).expanduser(),
    )
    report["invocation"] = [str(Path(sys.executable).resolve()), str(Path(__file__).resolve()), *sys.argv[1:]]
    report["workingDirectory"] = str(Path.cwd().resolve())
    report["preparationScriptSHA256"] = sha256(Path(__file__).resolve())
    out = Path(args.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
