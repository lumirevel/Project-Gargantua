#!/usr/bin/env python3
"""Build and run a hash-pinned IPOLE scalar Dexter hot-domain reference.

This is an *external patched reference*, not an independent validation of the
Dexter coefficient.  It keeps the pristine IPOLE source archive and executable
pins intact, applies a small auditable patch in a temporary extracted tree, and
then compares repeat runs of the patched executable with the pristine scalar
executable on the same Illinois a=+0.5 SANE snapshot/camera/units.

The comparison exercises the surrounding geodesic, GRMHD interpolation, and
unpolarized transfer implementation.  Both the project and this patch consume
the same pinned IPOLE/Symphony Dexter Stokes-I fit, so coefficient agreement is
not independent evidence for that fit itself.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path("/private/tmp/bh_external_grrt_dexter_hot_domain")
DEFAULT_SNAPSHOT = Path("/private/tmp/blackhole_external_grmhd_v3/torus.out0.05000.h5")
DEFAULT_ARCHIVE = Path(
    "/private/tmp/bh_reference_pins/"
    "ipole-7f7a482cf91125aeeeb9c431485bba680e8941d7.tar.gz"
)
DEFAULT_PRISTINE_EXE = Path("/private/tmp/blackhole_external_grmhd_v3/ipole_build/ipole")

IPOLE_COMMIT = "7f7a482cf91125aeeeb9c431485bba680e8941d7"
IPOLE_IMAGE = "ipole-probe-env:7f7a482"
CONTAINER_PLATFORM = "linux/arm64"
EXPECTED = {
    "snapshotSha256": "80c258fbdae757409179b5dfcdb216ad33b9fc6d50866f441b36f08e950dc7ba",
    "snapshotSizeBytes": 151038200,
    "sourceArchiveSha256": "ad91d68f7fdbf5be89d393f2c8db964e43f3b0849bdd2b166be94ddacf9e6527",
    "pristineExecutableSha256": "11ab0c93de31acbe21a5651dd37fd60a917cb2dfbe007653fd1b36a986dceba5",
    "containerImageId": "sha256:4996006a8dbd8cf2e7134578ea401dd074ee8136f01c97c7479cab089500f2d4",
    "pristineModelRadiationSha256": "28ef301c0966ba944e859fc70c838713a56650bffd84cbdb5723098014adf9ec",
    "pristineIharmModelSha256": "2b6765ee3bfd439ec24a090dd27a79ad109f30540d1d84acc319906cfb26ff7c",
    "pristineDexterSourceSha256": "63325439441c8f4be1997a148777b7d7a63ac406e3c3da14f8712ef0fe5c02e6",
    "patchSha256": "31dad1f48198b279fb95f87a3eaeed9fbba55071d3f5dfbdcfa0e84df10120e8",
    "patchedModelRadiationSha256": "70bd9f440a0babffc3f4f983993031a8e881e42c11d127873b602bc436fef62e",
    "patchedIharmModelSha256": "f901075116f45dd1ad9851453a0125af2f48161c46100511028061b9c593fffe",
    "patchedSourceTreeCanonicalSha256": "8931d4b26446824d32ab55c9ee382e92097561c37638a949c84c95a689e125f7",
    "patchedExecutableSha256": "bcaa98f4b279e1f45f4e493846b79fd7bff420380ac103300dad95ee770b6881",
    "containerPackageInventorySha256": "1e1d61d1538306a72e0aa49027705c2acb0ca5eab7a1694279fa313e9ffce71b",
}

# Common configuration inherited from benchmark_external_grrt_common_snapshot.py.
# IPOLE uses historical constants, hence the adjusted mass that makes its r_g
# equal to the common Blacklight/project mass scale.
IPOLE_MASS_MSUN = 6198253350.121601
M_UNIT_G = 1.0e25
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

# This patch touches IPOLE's common coefficient wrapper plus one iharm cutoff
# boundary comparison.  get_model_ne() first obtains get_model_sigma(X), which
# is locally interpolated, and rejects sigma > configured sigma_cut.
PATCH_TEXT = r"""diff --git a/src/model_radiation.c b/src/model_radiation.c
--- a/src/model_radiation.c
+++ b/src/model_radiation.c
@@ -222,10 +222,50 @@ void jar_calc_dist(int dist, int pol, double X[NDIM], double Kcon[NDIM],
     return;
   }
 
+  /*
+   * External scalar Dexter hot-domain reference patch.
+   *
+   * For the iharm model, the get_model_ne(X) call above has already applied
+   * the configured sigma cutoff to locally interpolated get_model_sigma(X).
+   * The benchmark input fixes sigma_cut=1, so sigma<=1 is retained.
+   * Apply the remaining published Dexter hot-domain limits only after all
+   * local fluid scalars, emitted frequency, and pitch angle are available.
+   * nu_critical intentionally omits Symphony's +1 Hz numerical floor; that
+   * floor remains in maxwell_juettner_dexter_I for coefficient evaluation.
+   */
+  if ((!pol || dist == E_UNPOL) && dist == E_DEXTER_THERMAL) {
+    double sin_theta = sin(theta);
+    if (!isfinite(Ne) || !isfinite(nu) || !isfinite(theta) ||
+        !isfinite(sin_theta) || !isfinite(paramsM.magnetic_field) ||
+        !isfinite(paramsM.theta_e) || !(Ne > 0.0) || !(nu > 0.0) ||
+        !(paramsM.magnetic_field >= 0.0) || !(sin_theta >= 0.0)) {
+      *jI = 0.0; *jQ = 0.0; *jU = 0.0; *jV = 0.0;
+      *aI = 0.0; *aQ = 0.0; *aU = 0.0; *aV = 0.0;
+      *rQ = 0.0; *rU = 0.0; *rV = 0.0;
+      return;
+    }
+    if (paramsM.magnetic_field == 0.0 || sin_theta == 0.0 ||
+        !(paramsM.theta_e > 3.0)) {
+      *jI = 0.0; *jQ = 0.0; *jU = 0.0; *jV = 0.0;
+      *aI = 0.0; *aQ = 0.0; *aU = 0.0; *aV = 0.0;
+      *rQ = 0.0; *rU = 0.0; *rV = 0.0;
+      return;
+    }
+    double nu_critical = 3.0 * EE * paramsM.magnetic_field * sin_theta /
+        (4.0 * M_PI * ME * CL) * paramsM.theta_e * paramsM.theta_e;
+    if (!isfinite(nu_critical) || !(nu_critical > 0.0) ||
+        !(nu > nu_critical)) {
+      *jI = 0.0; *jQ = 0.0; *jU = 0.0; *jV = 0.0;
+      *aI = 0.0; *aQ = 0.0; *aU = 0.0; *aV = 0.0;
+      *rQ = 0.0; *rU = 0.0; *rV = 0.0;
+      return;
+    }
+  }
+
   // Then, if performing unpolarized transport, calculate only what we need
   if (!pol || dist == E_UNPOL) {
     if (paramsM.distribution == paramsM.MAXWELL_JUETTNER) {
-      paramsM.dexter_fit = 2; // Signal symphony fits to use Leung+
+      paramsM.dexter_fit = (dist == E_DEXTER_THERMAL) ? 1 : 2;
       *jI = j_nu_fit(&paramsM, paramsM.STOKES_I);
       if(do_bremss) *jI += bremss_I(&paramsM, bremss_type);
       *jI /= nusq; // Avoids loss of precision in small numbers
diff --git a/model/iharm/model.c b/model/iharm/model.c
--- a/model/iharm/model.c
+++ b/model/iharm/model.c
@@ -568,7 +568,7 @@ double get_sigma_smoothfac(double sigma)
 {
   double sigma_above = sigma_cut;
   if (sigma_cut_high > 0) sigma_above = sigma_cut_high;
-  if (sigma < sigma_cut) return 1;
+  if (sigma <= sigma_cut) return 1;
   if (sigma >= sigma_above) return 0;
   double dsig = sigma_above - sigma_cut;
   return cos(M_PI / 2. / dsig * (sigma - sigma_cut));
"""


class BenchmarkError(RuntimeError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise BenchmarkError(message)


def _load_numeric_modules() -> tuple[Any, Any]:
    try:
        import h5py  # type: ignore
        import numpy  # type: ignore
        return h5py, numpy
    except (ImportError, ModuleNotFoundError):
        if os.environ.get("BH_EXTERNAL_GRRT_DEXTER_REEXEC") != "1":
            candidates = []
            if os.environ.get("BH_PYTHON"):
                candidates.append(Path(os.environ["BH_PYTHON"]).expanduser())
            candidates.append(Path.home() / "opt/anaconda3/bin/python3")
            for candidate in candidates:
                if candidate.is_file() or candidate.is_symlink():
                    env = dict(os.environ)
                    env["BH_EXTERNAL_GRRT_DEXTER_REEXEC"] = "1"
                    os.execve(str(candidate), [str(candidate), str(Path(__file__).resolve()), *sys.argv[1:]], env)
        raise


h5py, np = _load_numeric_modules()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def run_checked(
    command: list[str], *, cwd: Path | None = None, stdout_path: Path | None = None,
    stderr_path: Path | None = None,
) -> dict[str, Any]:
    start = time.monotonic()
    completed = subprocess.run(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    elapsed = time.monotonic() - start
    if stdout_path is not None:
        stdout_path.write_bytes(completed.stdout)
    if stderr_path is not None:
        stderr_path.write_bytes(completed.stderr)
    if completed.returncode != 0:
        raise BenchmarkError(
            f"command failed ({completed.returncode}): {command!r}\n"
            f"stdout:\n{completed.stdout.decode(errors='replace')[-4000:]}\n"
            f"stderr:\n{completed.stderr.decode(errors='replace')[-4000:]}"
        )
    return {
        "argv": command,
        "returnCode": completed.returncode,
        "elapsedSeconds": elapsed,
        "stdoutSha256": sha256_bytes(completed.stdout),
        "stderrSha256": sha256_bytes(completed.stderr),
    }


def safe_extract(archive: Path, destination: Path) -> Path:
    destination_resolved = destination.resolve()
    with tarfile.open(archive, "r:gz") as bundle:
        members = bundle.getmembers()
        roots = {Path(member.name).parts[0] for member in members if Path(member.name).parts}
        require(roots == {f"ipole-{IPOLE_COMMIT}"}, f"unexpected source archive roots: {sorted(roots)}")
        for member in members:
            target = (destination / member.name).resolve()
            require(
                target == destination_resolved or destination_resolved in target.parents,
                f"unsafe archive member: {member.name}",
            )
        bundle.extractall(destination)
    return destination / f"ipole-{IPOLE_COMMIT}"


def tree_manifest(root: Path, *, excluded_names: Iterable[str] = ()) -> dict[str, Any]:
    excluded = set(excluded_names)
    entries = []
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix()
        if Path(relative).name in excluded:
            continue
        entries.append({"path": relative, "sizeBytes": path.stat().st_size, "sha256": sha256_file(path)})
    payload = {"files": entries, "fileCount": len(entries)}
    payload["canonicalSha256"] = sha256_bytes(canonical_json(payload))
    return payload


def input_text(resolution: int, output_name: str) -> str:
    return f"""# Pinned IPOLE external patched scalar Dexter hot-domain reference.
dump /data/torus.out0.05000.h5
outfile /out/{output_name}
nx {resolution}
ny {resolution}
emission_type 4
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
# Cancels the pinned source's historical hard-coded -0.01 pixel offset.
xoff 0.01
yoff 0
eps 0.01
maxnstep 50000
bremss 0
qu_conv 0
quench_output 0
add_ppm 0
only_unpolarized 1
counterjet 0
trace 0
histo 0
"""


def docker_run_prefix(
    *, image: str, executable: Path, inputs: Path, outputs: Path, snapshot: Path,
) -> list[str]:
    return [
        "docker", "run", "--rm", "--network", "none", "--read-only",
        "--security-opt", "no-new-privileges", "--platform", CONTAINER_PLATFORM,
        "--tmpfs", "/tmp:rw,nosuid,nodev,size=64m",
        "--env", f"OMP_NUM_THREADS={THREADS}", "--user", f"{os.getuid()}:{os.getgid()}",
        "--workdir", "/work", "-v", f"{inputs.resolve()}:/work:ro",
        "-v", f"{outputs.resolve()}:/out:rw",
        "-v", f"{snapshot.resolve()}:/data/torus.out0.05000.h5:ro",
        "-v", f"{executable.resolve()}:/opt/reference-executable:ro",
        image, "/opt/reference-executable",
    ]


def execute_case(
    *, label: str, image: str, executable: Path, input_path: Path, output_path: Path,
    snapshot: Path, inputs_dir: Path, outputs_dir: Path, logs_dir: Path,
) -> dict[str, Any]:
    require(not output_path.exists(), f"refusing to overwrite {output_path}")
    command = docker_run_prefix(
        image=image, executable=executable, inputs=inputs_dir, outputs=outputs_dir, snapshot=snapshot,
    )
    command.extend(["-par", f"/work/{input_path.name}"])
    record = run_checked(
        command, stdout_path=logs_dir / f"{label}.stdout", stderr_path=logs_dir / f"{label}.stderr",
    )
    require(output_path.is_file(), f"{label} did not produce {output_path}")
    return {
        **record,
        "inputPath": str(input_path),
        "inputSha256": sha256_file(input_path),
        "outputPath": str(output_path),
        "outputSha256": sha256_file(output_path),
        "outputBytes": output_path.stat().st_size,
    }


def array_hash(array: Any) -> str:
    value = np.ascontiguousarray(np.asarray(array))
    if value.dtype.byteorder == ">" or (value.dtype.byteorder == "=" and sys.byteorder == "big"):
        value = value.byteswap().newbyteorder("<")
    prefix = canonical_json({"dtype": value.dtype.str, "shape": list(value.shape)})
    return sha256_bytes(prefix + value.tobytes(order="C"))


def h5_numeric_members(path: Path) -> dict[str, Any]:
    result: dict[str, Any] = {}
    with h5py.File(path, "r") as handle:
        def visitor(name: str, obj: Any) -> None:
            if isinstance(obj, h5py.Dataset):
                value = np.asarray(obj[()])
                if np.issubdtype(value.dtype, np.number) or np.issubdtype(value.dtype, np.bool_):
                    result[name] = {
                        "shape": list(value.shape), "dtype": str(value.dtype), "sha256": array_hash(value),
                    }
        handle.visititems(visitor)
    return result


def read_ipole(path: Path, resolution: int) -> dict[str, Any]:
    with h5py.File(path, "r") as handle:
        intensity = np.asarray(handle["unpol"][()], dtype=np.float64)
        tau = np.asarray(handle["tau"][()], dtype=np.float64)
        scale = float(handle["header/scale"][()])
        flux = float(handle["Ftot_unpol"][()])
        header = {
            "frequencyHz": float(handle["header/freqcgs"][()]),
            "rcamM": float(handle["header/camera/rcam"][()]),
            "thetaDeg": float(handle["header/camera/thetacam"][()]),
            "phiDeg": float(handle["header/camera/phicam"][()]),
            "dxM": float(handle["header/camera/dx"][()]),
            "dyM": float(handle["header/camera/dy"][()]),
            "nx": int(handle["header/camera/nx"][()]),
            "ny": int(handle["header/camera/ny"][()]),
            "mUnitG": float(handle["header/units/M_unit"][()]),
            "lUnitCm": float(handle["header/units/L_unit"][()]),
            "sigmaCut": float(handle["header/sigma_cut"][()]),
            "rLow": float(handle["header/electrons/rlow"][()]),
            "rHigh": float(handle["header/electrons/rhigh"][()]),
            "betaCrit": float(handle["header/electrons/beta_crit"][()]),
        }
    require(intensity.shape == (resolution, resolution), f"bad intensity shape {intensity.shape}")
    require(tau.shape == intensity.shape, "tau shape mismatch")
    require(bool(np.all(np.isfinite(intensity))) and bool(np.all(intensity >= 0.0)), "invalid intensity")
    require(bool(np.all(np.isfinite(tau))) and bool(np.all(tau >= 0.0)), "invalid tau")
    require(header["nx"] == resolution and header["ny"] == resolution, "resolution metadata mismatch")
    require(header["frequencyHz"] == FREQUENCY_HZ, "frequency metadata mismatch")
    require(header["rcamM"] == CAMERA_R_M and header["thetaDeg"] == CAMERA_THETA_DEG, "camera mismatch")
    require(header["sigmaCut"] == SIGMA_CUT and header["mUnitG"] == M_UNIT_G, "scale metadata mismatch")
    require(
        math.isclose(float(np.sum(intensity)) * scale, flux, rel_tol=2.0e-15, abs_tol=0.0),
        "raw intensity does not reproduce Ftot_unpol",
    )
    return {"intensity": intensity, "tau": tau, "scale": scale, "fluxJy": flux, "header": header}


def stats(array: Any) -> dict[str, Any]:
    value = np.asarray(array, dtype=np.float64)
    return {
        "shape": list(value.shape), "count": int(value.size), "min": float(value.min()),
        "max": float(value.max()), "mean": float(value.mean()), "sum": float(value.sum()),
        "nonzeroCount": int(np.count_nonzero(value)), "sha256": array_hash(value),
        "p50": float(np.percentile(value, 50.0)), "p90": float(np.percentile(value, 90.0)),
        "p99": float(np.percentile(value, 99.0)),
    }


def relative_difference(value: float, reference: float) -> float:
    return abs(value - reference) / abs(reference) if reference != 0.0 else (0.0 if value == 0.0 else math.inf)


def compare_arrays(patched: Any, pristine: Any) -> dict[str, Any]:
    a = np.asarray(patched, dtype=np.float64)
    b = np.asarray(pristine, dtype=np.float64)
    require(a.shape == b.shape, "array comparison shape mismatch")
    delta = a - b
    error2 = float(np.sum(delta * delta))
    a2 = float(np.sum(a * a))
    b2 = float(np.sum(b * b))
    ac = a.ravel() - float(a.mean())
    bc = b.ravel() - float(b.mean())
    denom = math.sqrt(float(np.sum(ac * ac) * np.sum(bc * bc)))
    correlation = float(np.sum(ac * bc) / denom) if denom > 0.0 else None
    return {
        "patchedMinusPristine": stats(delta),
        "nmsePatchedReference": error2 / a2 if a2 > 0.0 else None,
        "nmsePristineReference": error2 / b2 if b2 > 0.0 else None,
        "symmetricNMSE": 2.0 * error2 / (a2 + b2) if a2 + b2 > 0.0 else None,
        "pearsonCorrelation": correlation,
        "maxAbsoluteDifference": float(np.max(np.abs(delta))),
        "sumRelativeDifferencePristineReference": relative_difference(float(a.sum()), float(b.sum())),
        "newlyZeroPixelCount": int(np.count_nonzero((a == 0.0) & (b != 0.0))),
    }


def artifact_manifest(root: Path, exclusions: Iterable[str]) -> dict[str, Any]:
    excluded = set(exclusions)
    entries = []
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
    parser.add_argument("--ipole-archive", type=Path, default=DEFAULT_ARCHIVE)
    parser.add_argument("--pristine-executable", type=Path, default=DEFAULT_PRISTINE_EXE)
    parser.add_argument("--ipole-image", default=IPOLE_IMAGE)
    parser.add_argument("--resolution", type=int, default=16)
    parser.add_argument("--repeat-count", type=int, default=2)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    require(args.resolution > 0, "resolution must be positive")
    require(args.repeat_count >= 2, "at least two patched repeats are required")
    out = args.out.resolve()
    require(not out.exists(), f"refusing to overwrite output directory: {out}")
    inputs_dir = out / "inputs"
    outputs_dir = out / "outputs"
    logs_dir = out / "logs"
    provenance_dir = out / "provenance"
    build_dir = out / "build"
    for directory in (inputs_dir, outputs_dir, logs_dir, provenance_dir, build_dir):
        directory.mkdir(parents=True, exist_ok=False)

    snapshot = args.snapshot.resolve()
    archive = args.ipole_archive.resolve()
    pristine_exe = args.pristine_executable.resolve()
    require(snapshot.is_file() and archive.is_file() and pristine_exe.is_file(), "missing required input")
    observed = {
        "snapshotSha256": sha256_file(snapshot), "snapshotSizeBytes": snapshot.stat().st_size,
        "sourceArchiveSha256": sha256_file(archive),
        "pristineExecutableSha256": sha256_file(pristine_exe),
    }
    for key in ("snapshotSha256", "snapshotSizeBytes", "sourceArchiveSha256", "pristineExecutableSha256"):
        require(observed[key] == EXPECTED[key], f"pin mismatch for {key}: {observed[key]}")

    patch_path = provenance_dir / "ipole_scalar_dexter_hot_domain.patch"
    patch_path.write_text(PATCH_TEXT, encoding="utf-8")
    patch_sha = sha256_file(patch_path)
    require(patch_sha == EXPECTED["patchSha256"], f"patch pin mismatch: {patch_sha}")

    with tempfile.TemporaryDirectory(prefix="bh-ipole-dexter-hot-") as temporary:
        source_root = safe_extract(archive, Path(temporary))
        model_radiation = source_root / "src/model_radiation.c"
        iharm_model = source_root / "model/iharm/model.c"
        dexter_source = source_root / "src/symphony/maxwell_juettner_fits.c"
        require(sha256_file(model_radiation) == EXPECTED["pristineModelRadiationSha256"], "model_radiation pin mismatch")
        require(sha256_file(iharm_model) == EXPECTED["pristineIharmModelSha256"], "iharm model pin mismatch")
        require(sha256_file(dexter_source) == EXPECTED["pristineDexterSourceSha256"], "Dexter source pin mismatch")

        patch_run = run_checked(
            ["patch", "--batch", "--forward", "-p1", "-i", str(patch_path)], cwd=source_root,
            stdout_path=logs_dir / "patch.stdout", stderr_path=logs_dir / "patch.stderr",
        )
        patched_model_sha = sha256_file(model_radiation)
        require(patched_model_sha == EXPECTED["patchedModelRadiationSha256"], "patched model_radiation pin mismatch")
        require(sha256_file(iharm_model) == EXPECTED["patchedIharmModelSha256"], "patched iharm model pin mismatch")
        require(sha256_file(dexter_source) == EXPECTED["pristineDexterSourceSha256"], "patch altered Dexter fit")
        patched_source_manifest = tree_manifest(source_root)
        require(
            patched_source_manifest["canonicalSha256"] == EXPECTED["patchedSourceTreeCanonicalSha256"],
            "patched source-tree pin mismatch",
        )
        write_json(provenance_dir / "patched_source_manifest.json", patched_source_manifest)

        image_inspect_path = provenance_dir / "container_image_inspect.json"
        image_inspect_run = run_checked(
            ["docker", "image", "inspect", args.ipole_image], stdout_path=image_inspect_path,
            stderr_path=logs_dir / "container_image_inspect.stderr",
        )
        inspected = json.loads(image_inspect_path.read_text(encoding="utf-8"))
        require(len(inspected) == 1 and inspected[0]["Id"] == EXPECTED["containerImageId"], "container image ID mismatch")
        package_path = provenance_dir / "container_packages.tsv"
        package_run = run_checked(
            [
                "docker", "run", "--rm", "--network", "none", "--read-only",
                "--security-opt", "no-new-privileges", "--platform", CONTAINER_PLATFORM,
                args.ipole_image, "dpkg-query", "-W", "-f=${Package}\\t${Version}\\n",
            ], stdout_path=package_path, stderr_path=logs_dir / "container_packages.stderr",
        )
        require(
            sha256_file(package_path) == EXPECTED["containerPackageInventorySha256"],
            "container package-inventory pin mismatch",
        )

        build_run = run_checked(
            [
                "docker", "run", "--rm", "--network", "none", "--read-only",
                "--security-opt", "no-new-privileges", "--platform", CONTAINER_PLATFORM,
                "--tmpfs", "/tmp:rw,nosuid,nodev,size=256m", "--user", f"{os.getuid()}:{os.getgid()}",
                "--workdir", "/src", "-v", f"{source_root.resolve()}:/src:rw",
                args.ipole_image, "sh", "-lc", "make clean && make -j1",
            ], stdout_path=logs_dir / "build.stdout", stderr_path=logs_dir / "build.stderr",
        )
        built_source_exe = source_root / "ipole"
        require(built_source_exe.is_file(), "patched build did not produce ipole")
        patched_exe = build_dir / "ipole_scalar_dexter_hot_domain"
        shutil.copy2(built_source_exe, patched_exe)
        patched_exe.chmod(0o755)
        patched_exe_sha = sha256_file(patched_exe)
        require(patched_exe_sha == EXPECTED["patchedExecutableSha256"], "patched executable pin mismatch")

    ldd_path = provenance_dir / "patched_executable_ldd.txt"
    ldd_run = run_checked(
        [
            "docker", "run", "--rm", "--network", "none", "--read-only",
            "--security-opt", "no-new-privileges", "--platform", CONTAINER_PLATFORM,
            "-v", f"{patched_exe.resolve()}:/opt/ipole:ro", args.ipole_image, "ldd", "/opt/ipole",
        ], stdout_path=ldd_path, stderr_path=logs_dir / "patched_executable_ldd.stderr",
    )

    cases = []
    for lane, executable, count in (
        ("patched", patched_exe, args.repeat_count),
        ("pristine", pristine_exe, 2),
    ):
        for index in range(1, count + 1):
            label = f"{lane}_r{index}"
            output_name = f"{label}.h5"
            input_path = inputs_dir / f"{label}.par"
            input_path.write_text(input_text(args.resolution, output_name), encoding="utf-8")
            cases.append((label, executable, input_path, outputs_dir / output_name))

    run_records = {}
    member_manifests = {}
    decoded = {}
    for label, executable, input_path, output_path in cases:
        run_records[label] = execute_case(
            label=label, image=args.ipole_image, executable=executable, input_path=input_path,
            output_path=output_path, snapshot=snapshot, inputs_dir=inputs_dir,
            outputs_dir=outputs_dir, logs_dir=logs_dir,
        )
        member_manifests[label] = h5_numeric_members(output_path)
        decoded[label] = read_ipole(output_path, args.resolution)
    write_json(out / "numeric_member_manifest.json", member_manifests)

    def repeat_record(first: str, second: str) -> dict[str, Any]:
        keys_equal = set(member_manifests[first]) == set(member_manifests[second])
        mismatches = sorted(
            key for key in set(member_manifests[first]) & set(member_manifests[second])
            if member_manifests[first][key] != member_manifests[second][key]
        )
        return {
            "numericMembersExact": keys_equal and not mismatches,
            "mismatchedMembers": mismatches,
            "intensityArrayExact": bool(np.array_equal(decoded[first]["intensity"], decoded[second]["intensity"])),
            "tauArrayExact": bool(np.array_equal(decoded[first]["tau"], decoded[second]["tau"])),
            "fluxExact": decoded[first]["fluxJy"] == decoded[second]["fluxJy"],
            "wholeHdf5FileShaEqual": run_records[first]["outputSha256"] == run_records[second]["outputSha256"],
        }

    patched_repeat = repeat_record("patched_r1", "patched_r2")
    pristine_repeat = repeat_record("pristine_r1", "pristine_r2")
    require(all(patched_repeat[key] for key in ("numericMembersExact", "intensityArrayExact", "tauArrayExact", "fluxExact")), "patched run is not numerically deterministic")
    require(all(pristine_repeat[key] for key in ("numericMembersExact", "intensityArrayExact", "tauArrayExact", "fluxExact")), "pristine run is not numerically deterministic")

    patched = decoded["patched_r1"]
    pristine = decoded["pristine_r1"]
    require(bool(np.any(patched["intensity"] > 0.0)), "patched reference has no signal")
    require(bool(np.any(patched["tau"] > 0.0)), "patched reference has no optical depth")
    raw_dir = out / "raw"
    raw_dir.mkdir()
    raw_files = {}
    for name, value in (
        ("patched_I_native", patched["intensity"]), ("patched_tau_native", patched["tau"]),
        ("pristine_I_native", pristine["intensity"]), ("pristine_tau_native", pristine["tau"]),
        ("patched_minus_pristine_I_native", patched["intensity"] - pristine["intensity"]),
        ("patched_minus_pristine_tau_native", patched["tau"] - pristine["tau"]),
    ):
        path = raw_dir / f"{name}.npy"
        np.save(path, np.asarray(value, dtype=np.float64), allow_pickle=False)
        raw_files[name] = {"path": str(path), "sha256": sha256_file(path), **stats(value)}

    intensity_comparison = compare_arrays(patched["intensity"], pristine["intensity"])
    tau_comparison = compare_arrays(patched["tau"], pristine["tau"])
    flux_comparison = {
        "patchedJy": patched["fluxJy"], "pristineJy": pristine["fluxJy"],
        "patchedMinusPristineJy": patched["fluxJy"] - pristine["fluxJy"],
        "relativeDifferencePristineReference": relative_difference(patched["fluxJy"], pristine["fluxJy"]),
        "intensityToJyPerPixel": patched["scale"],
    }
    require(patched["scale"] == pristine["scale"], "pixel solid-angle scale changed")

    source_policy = {
        "cutOrder": [
            "iharm local primitive interpolation at the geodesic sample",
            "locally interpolated sigma=b^2/rho; exclude only sigma>1 (sigma=1 retained)",
            "construct local U^mu, b^mu; evaluate nu_emit=-k_mu U^mu and pitch angle",
            "validate finite positive local coefficient inputs; exact B=0 or sin(theta_B)=0 gives zero synchrotron",
            "exclude Theta_e<=3; strict accepted domain is Theta_e>3",
            "compute nu_c=3 e B sin(theta_B) Theta_e^2/(4 pi m_e c), without +1 Hz",
            "exclude nu_emit<=nu_c; strict accepted domain is nu_emit/nu_c>1",
            "evaluate unchanged pinned Symphony Dexter I with nu_s=nu_c+1 Hz",
            "set alpha_nu=j_nu/B_nu using unchanged IPOLE Planck/Kirchhoff closure",
            "perform unchanged IPOLE invariant unpolarized transfer",
        ],
        "strictInequalities": {"thetaE": "Theta_e>3", "frequency": "nu_emit/nu_c>1"},
        "sigmaPolicy": (
            "sigma<=1 inclusive after interpolation; input fixes sigma_cut=1 and the patch changes "
            "the pristine equality boundary from '<' to '<=' before its optional smoothing branch"
        ),
        "nuCriticalCgs": "3*e*B*sin(theta_B)*Theta_e^2/(4*pi*m_e*c)",
        "dexterEvaluationNuS": "nu_c+1 Hz",
        "dexterJNu": "n_e*e^2*nu/(2*sqrt(3)*c*Theta_e^2)*I_I(nu/(nu_c+1 Hz))",
        "dexterIFit": "2.5651*(1+1.92*x^(-1/3)+0.9977*x^(-2/3))*exp(-1.8899*x^(1/3))",
        "absorption": "Kirchhoff alpha_nu=j_nu/B_nu through pinned IPOLE Bnu_inv invariant convention",
        "bremsstrahlung": "explicitly disabled in the input",
        "constants": {
            "electronChargeStatC": 4.80320680e-10, "electronMassG": 9.1093826e-28,
            "speedLightCmPerS": 2.99792458e10, "planckErgS": 6.6260693e-27,
        },
    }

    build_record = {
        "patchApplication": patch_run, "containerImageInspect": image_inspect_run,
        "containerPackageInventory": package_run, "build": build_run, "ldd": ldd_run,
        "sourceArchiveSha256": observed["sourceArchiveSha256"], "patchSha256": patch_sha,
        "patchedModelRadiationSha256": patched_model_sha,
        "patchedSourceTreeManifestPath": str(provenance_dir / "patched_source_manifest.json"),
        "patchedSourceTreeCanonicalSha256": patched_source_manifest["canonicalSha256"],
        "patchedExecutablePath": str(patched_exe), "patchedExecutableSha256": patched_exe_sha,
        "containerImage": args.ipole_image, "containerImageId": inspected[0]["Id"],
        "containerImageInspectSha256": sha256_file(image_inspect_path),
        "containerPackageInventorySha256": sha256_file(package_path),
        "buildStdoutSha256": sha256_file(logs_dir / "build.stdout"),
        "buildStderrSha256": sha256_file(logs_dir / "build.stderr"),
        "lddSha256": sha256_file(ldd_path),
    }

    artifact_payload = artifact_manifest(
        out, exclusions={"artifact_manifest.json", "external_grrt_dexter_hot_domain_report.json", "final_manifest.json"},
    )
    write_json(out / "artifact_manifest.json", artifact_payload)
    report = {
        "schemaVersion": "blackhole.external-grrt-dexter-hot-domain.v1",
        "generatedAtUTC": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": "PASS-EXTERNAL-PATCHED-REFERENCE",
        "harnessExecutionPassed": True,
        "scientificPromotion": False,
        "classification": "external patched reference; not independent coefficient validation",
        "scope": "IPOLE scalar Dexter hot-domain full-executable comparator on one 16x16 evolved SANE snapshot",
        "claim": (
            "The hash-pinned minimal IPOLE patch executes the requested local sigma/Theta_e/nu_c domain policy "
            "deterministically and supplies an external full-executable reference for geodesic, interpolation, and "
            "scalar transfer comparison. It does not independently validate the shared Dexter coefficient."
        ),
        "codePin": {"project": "IPOLE", "commit": IPOLE_COMMIT},
        "provenance": {
            "expected": EXPECTED, "observed": observed, "build": build_record,
            "scriptPath": str(Path(__file__).resolve()), "scriptSha256": sha256_file(Path(__file__).resolve()),
            "artifactManifestPath": str(out / "artifact_manifest.json"),
            "artifactManifestSha256": sha256_file(out / "artifact_manifest.json"),
        },
        "snapshot": {
            "path": str(snapshot), "sha256": observed["snapshotSha256"],
            "sizeBytes": observed["snapshotSizeBytes"],
            "classification": "public evolved Illinois/KHARMA SANE a=+0.5 GRMHD snapshot",
        },
        "configuration": {
            "resolution": [args.resolution, args.resolution], "frequencyHz": FREQUENCY_HZ,
            "camera": {"rM": CAMERA_R_M, "thetaDeg": CAMERA_THETA_DEG, "phiDeg": CAMERA_PHI_DEG, "widthM": CAMERA_WIDTH_M, "fastLight": True},
            "units": {"massMsun": IPOLE_MASS_MSUN, "mUnitG": M_UNIT_G, "distancePc": DISTANCE_PC},
            "electronClosure": {"Rlow": R_LOW, "Rhigh": R_HIGH, "betaCrit": BETA_CRIT},
            "sourcePolicy": source_policy,
            "orientation": "IPOLE source-native arrays are [i(horizontal), j(vertical)]; no transform is applied in this pristine comparison",
        },
        "runs": run_records,
        "determinism": {
            "definition": "exact equality of every numeric HDF5 member plus raw I/tau/flux",
            "patched": patched_repeat, "pristine": pristine_repeat,
            "numericMemberManifestPath": str(out / "numeric_member_manifest.json"),
            "numericMemberManifestSha256": sha256_file(out / "numeric_member_manifest.json"),
        },
        "raw": {
            "specificIntensityUnits": "erg s^-1 cm^-2 Hz^-1 sr^-1",
            "tauUnits": "dimensionless", "fluxUnits": "Jy",
            "patched": {"I": stats(patched["intensity"]), "tau": stats(patched["tau"]), "fluxJy": patched["fluxJy"], "header": patched["header"]},
            "pristine": {"I": stats(pristine["intensity"]), "tau": stats(pristine["tau"]), "fluxJy": pristine["fluxJy"], "header": pristine["header"]},
            "npyArtifacts": raw_files,
            "fullNativeArrays": {
                "patchedI": patched["intensity"].tolist(), "patchedTau": patched["tau"].tolist(),
                "pristineI": pristine["intensity"].tolist(), "pristineTau": pristine["tau"].tolist(),
            },
        },
        "patchedVsPristine": {
            "importantInterpretation": "difference combines Dexter-vs-pristine-Leung coefficient selection and the new hot-domain exclusions",
            "intensity": intensity_comparison, "tau": tau_comparison, "flux": flux_comparison,
        },
        "limitations": [
            "Both the project candidate and patched IPOLE reference use the same pinned Symphony Dexter fit; coefficient validation is therefore not independent.",
            "This ticket tests one 16x16 fast-light image only; resolution, frequency, camera, and integration convergence are not established.",
            "No per-geodesic coefficient trace yet decomposes residual differences into geodesic, interpolation, coefficient-rounding, and transfer contributions.",
            "The patch fail-closes invalid coefficient inputs to zero because pristine IPOLE has no project-style invalid-ray terminal ledger.",
            "Blacklight is not part of this report; a same-formula patch needs a separate predeclared plasma-normalization contract.",
        ],
        "blacklight": {
            "status": "blocked-for-this-reference",
            "reason": (
                "A source patch is technically feasible, but pristine Blacklight uses a different thermal fit, "
                "newer physical constants, n_e=rho/m_p for this composition, and a slightly different Theta_e "
                "normalization. Forcing only the shared Dexter formula would conflate coefficient selection with "
                "plasma normalization; forcing IPOLE plasma constants as well would no longer be a minimal "
                "Blacklight-native patch. That choice requires a separately declared comparator contract."
            ),
            "independentCoefficientValidationWouldResult": False,
        },
    }
    report_path = out / "external_grrt_dexter_hot_domain_report.json"
    write_json(report_path, report)
    final_manifest = artifact_manifest(out, exclusions={"final_manifest.json"})
    write_json(out / "final_manifest.json", final_manifest)
    print(json.dumps({
        "status": report["status"], "report": str(report_path), "reportSha256": sha256_file(report_path),
        "patchSha256": patch_sha, "patchedExecutableSha256": patched_exe_sha,
        "finalManifestSha256": sha256_file(out / "final_manifest.json"),
        "patchedFluxJy": patched["fluxJy"], "pristineFluxJy": pristine["fluxJy"],
        "fluxRelativeDifference": flux_comparison["relativeDifferencePristineReference"],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BenchmarkError as error:
        print(f"FAIL: {error}", file=sys.stderr)
        raise SystemExit(1)
