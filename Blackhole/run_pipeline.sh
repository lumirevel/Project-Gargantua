#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ORIGINAL_CLI_ARGS=("$@")
SCRIPT_DIR="$ROOT_DIR/Blackhole/scripts"

# Accretion regime selector pre-pass (docs/realism/25_accretion_regime_selector_v1.md).
# --accretion auto|classify turns physical accretion inputs into the existing
# source flags (or refuses, exit 2).  Without --accretion nothing here runs.
ACCRETION_MODE=""
for acc_arg in "$@"; do
  if [[ "$acc_arg" == "--accretion" || "$acc_arg" == --accretion=* ]]; then ACCRETION_MODE="pending"; fi
done
if [[ -n "$ACCRETION_MODE" ]]; then
  acc_rest=()
  acc_sel=()
  ACCRETION_MODE=""
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --accretion=*) ACCRETION_MODE="${1#*=}"; shift; continue ;;
      --accretion|--accretion-mdot|--accretion-mdot-msun-yr|--accretion-alpha|--accretion-feeding|--accretion-override)
        if [[ $# -lt 2 ]]; then echo "error: accretion: $1 needs a value" >&2; exit 2; fi
        case "$1" in
          --accretion) ACCRETION_MODE="$2" ;;
          --accretion-mdot) acc_sel+=(--mdot "$2") ;;
          --accretion-mdot-msun-yr) acc_sel+=(--mdot-msun-yr "$2") ;;
          --accretion-alpha) acc_sel+=(--alpha "$2") ;;
          --accretion-feeding) acc_sel+=(--feeding "$2") ;;
          --accretion-override) acc_sel+=(--override "$2") ;;
        esac
        shift 2; continue ;;
    esac
    acc_rest+=("$1"); shift
  done
  case "$ACCRETION_MODE" in
    auto|classify) ;;
    *) echo "error: accretion: --accretion must be auto or classify" >&2; exit 2 ;;
  esac
  # First occurrence, as the renderer reads it; the selector refuses duplicates.
  acc_first() {
    local key="$1" i=0
    while [[ $i -lt ${#acc_rest[@]} ]]; do
      if [[ "${acc_rest[$i]}" == "$key" && $((i + 1)) -lt ${#acc_rest[@]} ]]; then
        printf '%s' "${acc_rest[$((i + 1))]}"
        return 0
      fi
      i=$((i + 1))
    done
    return 0
  }
  acc_cmd=("${BH_PYTHON:-python3}" -I "$ROOT_DIR/scripts/accretion_regime_selector_v1.py" --mode "$ACCRETION_MODE")
  acc_v="$(acc_first --bh-mass)"; if [[ -n "$acc_v" ]]; then acc_cmd+=(--mass-kg "$acc_v"); fi
  acc_v="$(acc_first --spin)"; if [[ -n "$acc_v" ]]; then acc_cmd+=(--spin "$acc_v"); fi
  acc_v="$(acc_first --metric)"; if [[ -n "$acc_v" ]]; then acc_cmd+=(--metric "$acc_v"); fi
  acc_out="$(acc_first --output)"
  if [[ -n "$acc_out" ]]; then acc_cmd+=(--sidecar "$acc_out.accretion.json"); fi
  if [[ ${#acc_sel[@]} -gt 0 ]]; then acc_cmd+=("${acc_sel[@]}"); fi
  acc_cmd+=(--)
  if [[ ${#acc_rest[@]} -gt 0 ]]; then acc_cmd+=("${acc_rest[@]}"); fi
  if [[ "$ACCRETION_MODE" == "classify" ]]; then
    exec "${acc_cmd[@]}"
  fi
  acc_emitted_text="$("${acc_cmd[@]}")" || exit $?
  acc_emitted=()
  while IFS= read -r acc_line; do
    if [[ -n "$acc_line" ]]; then acc_emitted+=("$acc_line"); fi
  done <<< "$acc_emitted_text"
  if [[ ${#acc_emitted[@]} -eq 0 ]]; then echo "error: accretion: the selector emitted no flags" >&2; exit 2; fi
  echo "info: accretion: regime thin, emitted ${acc_emitted[*]}" >&2
  if [[ ${#acc_rest[@]} -gt 0 ]]; then set -- "${acc_rest[@]}" "${acc_emitted[@]}"; else set -- "${acc_emitted[@]}"; fi
  ORIGINAL_CLI_ARGS=("$@")
fi
PROJECT_PATH="$ROOT_DIR/Blackhole.xcodeproj"
SCHEME="Blackhole"
CONFIGURATION="${BH_BUILD_CONFIGURATION:-Release}"
case "$CONFIGURATION" in
  Debug|Release|PreviewRelease) ;;
  *)
    echo "error: BH_BUILD_CONFIGURATION must be Debug, Release, or PreviewRelease" >&2
    exit 2
    ;;
esac
DERIVED_DATA_PATH="${BH_DERIVED_DATA_PATH:-/tmp/BlackholeDD_rebuild}"
BIN_PATH="$DERIVED_DATA_PATH/Build/Products/$CONFIGURATION/Blackhole"
COLLISIONS_OUT="${BH_COLLISIONS_OUT:-$ROOT_DIR/collisions.bin}"
IMAGE_OUT="${BH_IMAGE_OUT:-$ROOT_DIR/blackhole_gpu.png}"
NO_BUILD=0
MODE="fast"
COLLISIONS_MODE="auto"
COLLISIONS_POLICY="temp"
PIPELINE_MODE="gpu-only"
SSAA=1
SSAA_EXPLICIT=0
WIDTH_SET=0
HEIGHT_SET=0
WIDTH_VALUE=""
HEIGHT_VALUE=""
TILE_SIZE_VALUE=""
TILE_SIZE_EXPLICIT=0
COLLISIONS_OUT_EXPLICIT=0
METRIC_VALUE="schwarzschild"
METRIC_EXPLICIT=0
MAX_STEPS_VALUE=""
KERR_SUBSTEPS_VALUE=""
SPECTRAL_STEP_VALUE="5.0"
EXPOSURE_VALUE=""
DISK_ATLAS_WIDTH_VALUE=""
DISK_ATLAS_HEIGHT_VALUE=""
DISK_ATLAS_R_MIN_VALUE=""
DISK_ATLAS_R_MAX_VALUE=""
DISK_ATLAS_R_WARP_VALUE=""
DISK_ATLAS_STACK_VALUE=""
DISK_HDF5_PATH=""
DISK_HDF5_NEXT_PATH=""
DISK_HDF5_TIME_BLEND=""
DISK_PLUTO_MODE=0
DISK_HDF5_PRESET="auto"
DISK_HDF5_ATLAS_MODE="slice"
DISK_HDF5_PHOTOSPHERE_H_OVER_R=""
DISK_HDF5_PHOTOSPHERE_CONTRAST=""
DISK_HDF5_PHOTOSPHERE_MAX_RATIO=""
DISK_HDF5_PHOTOSPHERE_VELOCITY_SOURCE=""
DISK_HDF5_PHOTOSPHERE_CORONA_MIX=""
DISK_HDF5_PHOTOSPHERE_CORONA_H_OVER_R=""
DISK_HDF5_OUT=""
DISK_HDF5_OUT_EXPLICIT=0
DISK_HDF5_R_TO_RS=""
DISK_HDF5_KEPLER_GM=""
DISK_HDF5_R_KEY=""
DISK_HDF5_PHI_KEY=""
DISK_HDF5_RHO_KEY=""
DISK_HDF5_TEMP_KEY=""
DISK_HDF5_VR_KEY=""
DISK_HDF5_VPHI_KEY=""
DISK_HDF5_VZ_KEY=""
DISK_HDF5_BR_KEY=""
DISK_HDF5_BPHI_KEY=""
DISK_HDF5_BZ_KEY=""
DISK_HDF5_THETA_KEY=""
DISK_HDF5_THETA_INDEX=""
DISK_HDF5_DENSITY_P_LO=""
DISK_HDF5_DENSITY_P_HI=""
DISK_HDF5_THETA_AVERAGE=0
DISK_HDF5_DENSITY_LOG=0
DISK_HDF5_TEMP_IS_SCALE=0
DISK_HDF5_VR_IS_RATIO=0
DISK_HDF5_VPHI_IS_SCALE=0
DISK_HDF5_FLOW=0
DISK_HDF5_SAMPLE=0
DISK_HDF5_SAMPLE_OUT=""
DISK_HDF5_SAMPLE_OUT_EXPLICIT=0
DISK_HDF5_SAMPLE_NR="96"
DISK_HDF5_SAMPLE_NTH="64"
DISK_HDF5_SAMPLE_NPHI="192"
DISK_HDF5_SAMPLE_SPIN=""
DISK_HDF5_SAMPLE_R_IN=""
DISK_HDF5_SAMPLE_R_MAX_PRESSURE=""
DISK_HDF5_SAMPLE_N_POLY=""
DISK_HDF5_SAMPLE_TARGET_BETA=""
DISK_HDF5_SAMPLE_RHO_CUT_FRAC=""
DISK_HDF5_SAMPLE_PERTURB=""
DISK_HDF5_SAMPLE_SEED=""
DISK_HDF5_SAMPLE_SIGMA_MAX=""
DISK_IC_SEED=""
DISK_IC_AMP=""
DISK_IC_SCALE=""
DISK_IC_ENABLE=0
DISK_IC_SEED_VAL=""
DISK_IC_AMP_VAL=""
DISK_IC_SCALE_VAL=""
DISK_VOLUME_VALUE=""
DISK_VOLUME_SET=0
DISK_VOLUME_REQUESTED=0
DISK_VOLUME_HDF5_PATH=""
DISK_VOLUME_OUT=""
DISK_VOLUME_OUT_EXPLICIT=0
DISK_VOLUME_NR="128"
DISK_VOLUME_NPHI="256"
DISK_VOLUME_NZ="72"
DISK_VOLUME_Z_MAX=""
DISK_VOLUME_R_OVERRIDE=""
DISK_VOLUME_PHI_OVERRIDE=""
DISK_VOLUME_Z_OVERRIDE=""
DISK_VOLUME_TAU_SCALE=""
DISK_VOL0_VALUE=""
DISK_VOL1_VALUE=""
DISK_META_VALUE=""
DISK_VOL0_SET=0
DISK_VOL1_SET=0
DISK_META_SET=0
DISK_GRMHD_NR="128"
DISK_GRMHD_NPHI="256"
DISK_GRMHD_NZ="72"
DISK_GRMHD_Z_MAX=""
DISK_GRMHD_R_WARP="0.65"
DISK_GRMHD_U_TO_THETAE=""
DISK_GRMHD_ELECTRON_MODEL="auto"
DISK_GRMHD_ELECTRON_R_LOW="1.0"
DISK_GRMHD_ELECTRON_R_HIGH="20.0"
DISK_GRMHD_U_TO_THETAE_SET=0
DISK_GRMHD_ELECTRON_MODEL_SET=0
DISK_GRMHD_ELECTRON_R_LOW_SET=0
DISK_GRMHD_ELECTRON_R_HIGH_SET=0
DISK_GRMHD_ADIABATIC_GAMMA="1.3333333333333333"
DISK_GRMHD_ADIABATIC_GAMMA_SET=0
DISK_GRMHD_PHYSICAL_UNITS="auto"
DISK_GRMHD_MDOT_CODE=""
DISK_GRMHD_MDOT_CODE_PROVENANCE=""
DISK_GRMHD_RHO0_G_CM3=""
DISK_GRMHD_M_UNIT_G=""
DISK_GRMHD_COMPOSITION="auto"
DISK_GRMHD_HYDROGEN_MASS_FRACTION=""
GRMHD_BLACK_HOLE_MASS_KG="1.0e35"
GRMHD_TARGET_MDOT_KG_S=""
GRMHD_TARGET_MDOT_EDD=""
GRMHD_EDDINGTON_EFFICIENCY=""
DISK_GRMHD_NATIVE_3D="auto"
DISK_GRMHD_VELOCITY_MODE="auto"
DISK_GRMHD_PHI_CONTRAST=""
DISK_GRMHD_PHI_CONTRAST_MAX_RATIO=""
DISK_GRMHD_PHI_RESIDUAL_SMOOTH=""
DISK_GRMHD_PHI_RESIDUAL_SMOOTH_PASSES=""
DISK_GRMHD_RZ_RESIDUAL_SMOOTH=""
DISK_GRMHD_RZ_RESIDUAL_SMOOTH_PASSES=""
GRMHD_SOURCE_FIDELITY_POLICY="not-applicable"
DISK_GRMHD_DEBUG=""
DISK_HDF5_U0_KEY=""
TEMP_HDF5_ATLAS=""
TEMP_HDF5_SAMPLE=""
TEMP_HDF5_FLOW_PROFILE=""
TEMP_HDF5_VOLUME=""
TEMP_HDF5_VOL0=""
TEMP_HDF5_VOL1=""
TEMP_HDF5_VOLMETA=""
TEMP_HDF5_IC_MAIN=""
TEMP_HDF5_IC_VOLUME=""
TEMP_COLLISIONS=""
GRMHD_NATIVE_ATTEST_QUERIES="${BH_GRMHD_NATIVE_ATTEST_QUERIES:-192}"
GRMHD_NATIVE_INPUT_TRANSFORMED=0
DISK_ORBITAL_BOOST_SET=0
DISK_RADIAL_DRIFT_SET=0
DISK_TURBULENCE_SET=0
DISK_ORBITAL_BOOST_INNER_SET=0
DISK_ORBITAL_BOOST_OUTER_SET=0
DISK_RADIAL_DRIFT_INNER_SET=0
DISK_RADIAL_DRIFT_OUTER_SET=0
DISK_TURBULENCE_INNER_SET=0
DISK_TURBULENCE_OUTER_SET=0
DISK_FLOW_STEP_SET=0
DISK_FLOW_STEPS_SET=0

SWIFT_ARGS=()
PY_ARGS=()
PY_MODE=0
LOOK_SET=0
LOOK_USER_SET=0
LOOK_VALUE=""
PRESET_VALUE=""
ETA_SCRIPT="$SCRIPT_DIR/pipeline_eta.py"
ETA_HISTORY_OLD="$ROOT_DIR/.pipeline_eta_history.json"
ETA_HISTORY="${BH_ETA_HISTORY:-$ROOT_DIR/pipeline_eta_history.json}"
ETA_RELAY="${BH_ETA_RELAY:-errors}"
COMPOSE_BACKEND="python"
MATCH_CPU=1
GPU_FULL_COMPOSE=0
GPU_STREAM_LINEAR32=0
HDR_INTERMEDIATE_REQUESTED=0
HDR_INTERMEDIATE_AUTO=0
LINEAR32_OUT=""
LINEAR32_OUT_EXPLICIT=0
SCIENTIFIC_MASTER_REQUESTED=0
PRESENTATION_MODE_VALUE=""
PRESENTATION_MODE_EXPLICIT=0
SCIENCE_REGIME_VALUE=""
SCIENCE_REGIME_SET=0
MRI_SOURCE_CONTRACT=0
LEGACY_BH_FINISH_GRMHD=0
LEGACY_THIN_DISK_PRESET_DEFAULT=0
SOURCE_MODEL_VALUE=""
SOURCE_MODEL_SET=0
SOURCE_QUALITY_VALUE=""
SOURCE_QUALITY_SET=0
EXPERIMENTAL_SOURCE_MODE=0
DEBUG_SOURCE_MODE_VALUE=""
LEGACY_COMPOSE_OVERRIDE=""
DISK_MODEL_VALUE="auto"
DISK_MODEL_SET=0
DISK_ATLAS_VALUE=""
DISK_ATLAS_SET=0
DISK_PHYSICS_MODE_VALUE=""
DISK_MODE_ARG_PRESENT=0
DISK_REPR_VALUE=""
DISK_REPR_SET=0
DISK_SOURCE_VALUE=""
DISK_SOURCE_SET=0
PIPELINE_ARG_PRESENT=0
PYTHON_BIN="${BH_PYTHON:-python3}"
VERIFY_REF=""
VERIFY_OUT=""
VERIFY_MAX_RMSE=""
VERIFY_MAX_REL_L2=""
VERIFY_MASK_LUMA=""
STOKES_OUT=""
STOKES_PNG=""
STOKES_POL_FRAC=""
STOKES_FARADAY=""
STOKES_PITCH_DEG=""
STOKES_INTENSITY_MODEL=""
CAMERA_RAW_OUT=""
CAMERA_RAW_FORMAT="bayer-rggb-f32"
SCIENCE_CERTIFICATION_VALUE="none"
SCIENCE_CERTIFICATION_COUNT=0
PAPER_GRADE_ALIAS_COUNT=0
PROMOTION_LEDGER_PATH=""
PROMOTION_LEDGER_COUNT=0
SCIENCE_EVIDENCE_SIGNATURE_PATH=""
SCIENCE_EVIDENCE_SIGNATURE_COUNT=0
CLAIM_PROFILE_VALUE=""
CLAIM_PROFILE_COUNT=0
SCIENCE_CERTIFIED_BIN_PATH=""
SCIENCE_LEDGER_VALIDATION_JSON=""

ensure_parent_dir() {
  local path="$1"
  local dir
  dir="$(dirname "$path")"
  if [[ -n "$dir" && "$dir" != "." ]]; then
    mkdir -p "$dir"
  fi
}
STOKES_NU_OBS_HZ=""

canonical_renderer_path() {
  "$PYTHON_BIN" - "$1" <<'PY'
from pathlib import Path
import sys
print(Path(sys.argv[1]).resolve())
PY
}

is_complete_renderer_product_pair() {
  local candidate="$1"
  local metallib
  local manifest
  metallib="$(dirname "$candidate")/default.metallib"
  manifest="$(dirname "$candidate")/renderer_product_pair_v1.json"
  [[ -x "$candidate" && -f "$metallib" && -s "$metallib" && -f "$manifest" && -s "$manifest" ]] || return 1
  "$PYTHON_BIN" - "$candidate" "$manifest" "$ROOT_DIR" "$CONFIGURATION" <<'PY'
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

binary = Path(sys.argv[1]).resolve()
manifest_path = Path(sys.argv[2]).resolve()
root = Path(sys.argv[3]).resolve()
configuration = sys.argv[4]
metallib = binary.parent / "default.metallib"

def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()

try:
    if not binary.is_file() or not metallib.is_file() or metallib.stat().st_size <= 0:
        raise ValueError("incomplete artifact pair")
    raw_manifest = manifest_path.read_bytes()
    if not raw_manifest or len(raw_manifest) > 16 * 1024:
        raise ValueError("invalid manifest size")
    manifest = json.loads(raw_manifest)
    expected_math = (
        "fast-preview-non-scientific"
        if configuration == "PreviewRelease"
        else "safe-precise"
    )
    required_manifest = {
        "schema": "blackhole-renderer-product-pair-v1",
        "executableFileName": binary.name,
        "executableSHA256": digest(binary),
        "metalLibraryFileName": "default.metallib",
        "metalLibrarySHA256": digest(metallib),
        "metalLibraryLoadPolicy": "executable-adjacent-v1",
        "productPairPolicy": "adjacent-sha256-manifest-v1",
        "metalMathMode": expected_math,
        "atlasStackProtocol": "schema-v3-linear-clamped-axisymmetric-local-moments-v1",
        "serveTimeProtocol": "time-phase-seq-fast-v1",
        "sourceSelection": "renderer-product-pair-xcfilelist-v1",
    }
    if any(manifest.get(key) != value for key, value in required_manifest.items()):
        raise ValueError("manifest contract mismatch")

    file_list = root / "scripts/renderer_product_pair_inputs.xcfilelist"
    text = file_list.read_text(encoding="utf-8")
    entries = text.splitlines()
    if not entries or any(not entry for entry in entries):
        raise ValueError("empty or blank xcfilelist entry")
    if entries != sorted(entries) or len(entries) != len(set(entries)):
        raise ValueError("xcfilelist is not unique and bytewise sorted")
    prefix = "$(SRCROOT)/"
    relative_paths = []
    for entry in entries:
        if not entry.startswith(prefix):
            raise ValueError("xcfilelist entry is outside SRCROOT")
        relative = entry[len(prefix):]
        parts = Path(relative).parts
        allowed_special = {
            "Blackhole.xcodeproj/project.pbxproj",
            "scripts/renderer_product_pair_inputs.xcfilelist",
            "scripts/write_renderer_product_pair_manifest.sh",
        }
        if ".." in parts or (
            relative not in allowed_special
            and not (
                relative.startswith("Blackhole/")
                and Path(relative).suffix.lower() in {".swift", ".metal", ".metalh"}
            )
        ):
            raise ValueError("unsupported xcfilelist entry")
        source = root / relative
        if source.is_symlink() or not source.is_file():
            raise ValueError("missing or non-regular xcfilelist input")
        if root not in source.resolve().parents:
            raise ValueError("xcfilelist input resolves outside root")
        relative_paths.append(relative)

    actual_paths = {
        "Blackhole.xcodeproj/project.pbxproj",
        "scripts/renderer_product_pair_inputs.xcfilelist",
        "scripts/write_renderer_product_pair_manifest.sh",
    }
    actual_paths.update(
        path.relative_to(root).as_posix()
        for path in (root / "Blackhole").rglob("*")
        if path.is_file() and path.suffix.lower() in {".swift", ".metal", ".metalh"}
    )
    if set(relative_paths) != actual_paths:
        raise ValueError("xcfilelist does not exactly match renderer source selection")

    # A source can change after its compiler task but before the final manifest
    # phase. In that race the manifest may honestly describe the new source
    # bytes while the executable or metallib still contains the old program.
    # Reject that product even when every content hash is internally consistent.
    binary_mtime_ns = binary.stat().st_mtime_ns
    metallib_mtime_ns = metallib.stat().st_mtime_ns
    manifest_mtime_ns = manifest_path.stat().st_mtime_ns
    project_mtime_ns = (root / "Blackhole.xcodeproj/project.pbxproj").stat().st_mtime_ns
    if project_mtime_ns > min(binary_mtime_ns, metallib_mtime_ns):
        raise ValueError("project changed after a renderer artifact was produced")
    for relative in relative_paths:
        path = root / relative
        source_mtime_ns = path.stat().st_mtime_ns
        if source_mtime_ns > manifest_mtime_ns:
            raise ValueError("renderer input changed after the pair manifest was produced")
        suffix = path.suffix.lower()
        if suffix == ".swift" and source_mtime_ns > binary_mtime_ns:
            raise ValueError("Swift input changed after the executable was produced")
        if suffix in {".metal", ".metalh"} and source_mtime_ns > metallib_mtime_ns:
            raise ValueError("Metal input changed after the metallib was produced")

    aggregate = hashlib.sha256()
    for relative in relative_paths:
        path = root / relative
        aggregate.update(relative.encode("utf-8"))
        aggregate.update(b"\0")
        aggregate.update(digest(path).encode("ascii"))
        aggregate.update(b"\0")
        aggregate.update(str(path.stat().st_size).encode("ascii"))
        aggregate.update(b"\n")
    if manifest.get("sourceFileCount") != len(relative_paths):
        raise ValueError("source file-count mismatch")
    if manifest.get("sourceAggregateSHA256") != aggregate.hexdigest():
        raise ValueError("source aggregate mismatch")

    with tempfile.TemporaryFile() as output:
        result = subprocess.run(
            [str(binary), "--print-build-contract"],
            stdout=output,
            stderr=subprocess.DEVNULL,
            timeout=1.25,
            check=False,
        )
        if result.returncode != 0:
            raise ValueError("build-contract query failed")
        output.seek(0)
        raw_contract = output.read(16 * 1024 + 1)
    if not raw_contract or len(raw_contract) > 16 * 1024:
        raise ValueError("invalid build-contract size")
    contract = json.loads(raw_contract)
    if contract.get("schema") != "blackhole-renderer-build-contract-v3":
        raise ValueError("build-contract schema mismatch")
    if contract.get("packedABIValidated") is not True:
        raise ValueError("packed ABI was not validated")
    if contract.get("productPairManifestSHA256") != hashlib.sha256(raw_manifest).hexdigest():
        raise ValueError("manifest digest mismatch")
except (OSError, ValueError, json.JSONDecodeError, subprocess.SubprocessError):
    raise SystemExit(1)
PY
}

resolve_no_build_binary_path() {
  local candidate=""
  local selected=""
  local selected_mtime=-1
  local mtime=0

  for candidate in \
    "$DERIVED_DATA_PATH/Build/Products/$CONFIGURATION/Blackhole" \
    "$ROOT_DIR/.DerivedData/Build/Products/$CONFIGURATION/Blackhole"
  do
    candidate="$(canonical_renderer_path "$candidate")" || continue
    if is_complete_renderer_product_pair "$candidate"; then
      printf '%s\n' "$candidate"
      return 0
    fi
  done

  for candidate in \
    "$HOME"/Library/Developer/Xcode/DerivedData/Blackhole-*/Build/Products/"$CONFIGURATION"/Blackhole
  do
    candidate="$(canonical_renderer_path "$candidate")" || continue
    is_complete_renderer_product_pair "$candidate" || continue
    mtime="$(stat -f '%m' "$candidate" 2>/dev/null || printf '0')"
    if (( mtime > selected_mtime )); then
      selected="$candidate"
      selected_mtime="$mtime"
    fi
  done

  if [[ -n "$selected" ]]; then
    printf '%s\n' "$selected"
  else
    return 1
  fi
}

case "$ETA_RELAY" in
  always|errors|none) ;;
  *)
    echo "error: BH_ETA_RELAY must be one of always, errors, none" >&2
    exit 2
    ;;
esac

cleanup_temp_artifacts() {
  if [[ -n "${TEMP_COLLISIONS:-}" ]]; then
    rm -f "${TEMP_COLLISIONS}" "${TEMP_COLLISIONS}.json"
  fi
  if [[ -n "${LINEAR32_OUT:-}" && "${GPU_STREAM_LINEAR32:-0}" -eq 1 && "${LINEAR32_OUT_EXPLICIT:-0}" -eq 0 && -n "${TEMP_COLLISIONS:-}" ]]; then
    rm -f "${LINEAR32_OUT}" "${LINEAR32_OUT}.json"
  fi
  if [[ -n "${TEMP_HDF5_ATLAS:-}" ]]; then
    rm -f "${TEMP_HDF5_ATLAS}" "${TEMP_HDF5_ATLAS}.json"
  fi
  if [[ -n "${TEMP_HDF5_SAMPLE:-}" ]]; then
    rm -f "${TEMP_HDF5_SAMPLE}"
  fi
  if [[ -n "${TEMP_HDF5_FLOW_PROFILE:-}" ]]; then
    rm -f "${TEMP_HDF5_FLOW_PROFILE}"
  fi
  if [[ -n "${TEMP_HDF5_VOLUME:-}" ]]; then
    rm -f "${TEMP_HDF5_VOLUME}" "${TEMP_HDF5_VOLUME}.json"
  fi
  if [[ -n "${TEMP_HDF5_VOL0:-}" ]]; then
    rm -f "${TEMP_HDF5_VOL0}"
  fi
  if [[ -n "${TEMP_HDF5_VOL1:-}" ]]; then
    rm -f "${TEMP_HDF5_VOL1}"
  fi
  if [[ -n "${TEMP_HDF5_VOLMETA:-}" ]]; then
    rm -f "${TEMP_HDF5_VOLMETA}"
  fi
  if [[ -n "${TEMP_HDF5_IC_MAIN:-}" ]]; then
    rm -f "${TEMP_HDF5_IC_MAIN}"
  fi
  if [[ -n "${TEMP_HDF5_IC_VOLUME:-}" ]]; then
    rm -f "${TEMP_HDF5_IC_VOLUME}"
  fi
}

trap cleanup_temp_artifacts EXIT

default_cache_root() {
  if [[ "$(uname -s)" == "Darwin" && -n "${HOME:-}" ]]; then
    printf '%s\n' "$HOME/Library/Caches/Blackhole/physics-artifacts-v1"
  else
    printf '%s\n' "${TMPDIR:-/tmp}/blackhole_cache"
  fi
}

# HDF5 conversion and attestation products are content-addressed and can be
# expensive.  Keep them in the user's persistent OS cache by default so a
# reboot does not force the user to prepare scientific inputs again.  Tests and
# controlled deployments retain the explicit BH_CACHE_ROOT override.
CACHE_ROOT="${BH_CACHE_ROOT:-$(default_cache_root)}"

compute_cache_key() {
  printf '%s\0' "$@" | shasum -a 256 | awk '{print $1}'
}

file_stamp() {
  local path="$1"
  stat -f '%m:%z' "$path"
}

file_sha256() {
  shasum -a 256 "$1" | awk '{print $1}'
}

renderer_source_aggregate_sha256() {
  "$PYTHON_BIN" - "$ROOT_DIR" <<'PY'
import hashlib
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
source_list = root / "scripts" / "renderer_product_pair_inputs.xcfilelist"
entries = source_list.read_text(encoding="utf-8").splitlines()
prefix = "$(SRCROOT)/"
if not entries or any(not entry.startswith(prefix) for entry in entries):
    raise SystemExit("invalid renderer product-pair source list")
relative_paths = [entry[len(prefix):] for entry in entries]
if relative_paths != sorted(set(relative_paths)):
    raise SystemExit("renderer product-pair source list must be sorted and unique")
digest = hashlib.sha256()
for relative in relative_paths:
    if not relative or relative.startswith("../") or "/../" in relative:
        raise SystemExit("renderer product-pair source path escapes repository")
    path = root / relative
    if not path.is_file() or path.is_symlink():
        raise SystemExit(f"missing/non-regular renderer product source: {path}")
    content = hashlib.sha256(path.read_bytes()).hexdigest()
    digest.update(relative.encode("utf-8") + b"\0")
    digest.update(content.encode("ascii") + b"\0")
    digest.update(str(path.stat().st_size).encode("ascii") + b"\n")
print(digest.hexdigest())
PY
}

run_cached_build() {
  local target="$1"
  shift
  local lockdir="${target}.lock"
  local recoverydir="${lockdir}.recovery"
  local owner_file="$lockdir/owner"
  local owner_temporary="$lockdir/.owner.tmp.$$"
  local timeout_seconds="${BH_CACHE_LOCK_TIMEOUT_SECONDS:-120}"
  local stale_seconds="${BH_CACHE_LOCK_STALE_SECONDS:-3600}"
  local owner_grace_seconds="${BH_CACHE_LOCK_OWNER_GRACE_SECONDS:-5}"
  local started_at now owner_pid owner_timestamp age stale
  if ! [[ "$timeout_seconds" =~ ^[0-9]+$ && "$stale_seconds" =~ ^[0-9]+$ && "$owner_grace_seconds" =~ ^[0-9]+$ ]]; then
    echo "error: cache lock timeout/stale/grace settings must be non-negative integer seconds" >&2
    return 2
  fi
  if [[ -f "$target" ]]; then
    return 0
  fi
  started_at="$(date +%s)"
  while true; do
    # A stale-lock remover owns recoverydir while it revalidates and removes
    # the old inode.  A contender that passed this pre-check concurrently must
    # also check recoverydir after mkdir and relinquish its fresh lock.  This
    # closes the two-waiter race where one waiter could otherwise delete a
    # newly recreated lock owned by another writer.
    if [[ ! -d "$recoverydir" ]] && mkdir "$lockdir" 2>/dev/null; then
      if [[ -d "$recoverydir" ]]; then
        rmdir "$lockdir" 2>/dev/null || true
        sleep 0.1
        continue
      fi
      break
    fi
    if [[ -f "$target" ]]; then
      return 0
    fi
    if [[ -d "$recoverydir" ]]; then
      now="$(date +%s)"
      if (( now - started_at >= timeout_seconds )); then
        echo "error: timed out waiting for cache lock recovery after ${timeout_seconds}s: $lockdir" >&2
        return 75
      fi
      sleep 0.1
      continue
    fi
    now="$(date +%s)"
    stale=0
    owner_pid=""
    owner_timestamp=""
    if [[ -f "$owner_file" ]]; then
      read -r owner_pid owner_timestamp < "$owner_file" || true
      if ! [[ "$owner_pid" =~ ^[0-9]+$ && "$owner_timestamp" =~ ^[0-9]+$ ]]; then
        owner_timestamp="$(stat -f '%m' "$owner_file" 2>/dev/null || printf '%s' "$now")"
        age=$((now - owner_timestamp))
        # The owner record is published immediately after mkdir but is not a
        # transactional file.  Treat a briefly partial record like the
        # ownerless creation window, not as proof that the active lock is dead.
        if (( age >= owner_grace_seconds )); then
          stale=1
        fi
      else
        age=$((now - owner_timestamp))
        # Never age-steal a lock from a confirmed-live PID.  Native HDF5
        # attestation and large public products can legitimately exceed an
        # hour; deleting their lock would admit two writers to one atomic
        # artifact set.  stale_seconds remains accepted for compatibility but
        # applies only as operator context, never as authority over kill -0.
        if ! kill -0 "$owner_pid" 2>/dev/null; then
          stale=1
        fi
      fi
    else
      owner_timestamp="$(stat -f '%m' "$lockdir" 2>/dev/null || printf '%s' "$now")"
      age=$((now - owner_timestamp))
      # A process can die in the narrow window between mkdir and owner-file
      # publication.  Such an ownerless lock is never a live-build proof, so
      # recover it after a short creation grace rather than making the next
      # invocation wait the full general stale/timeout interval.
      if (( age >= owner_grace_seconds )); then
        stale=1
      fi
    fi
    if (( stale == 1 )); then
      if mkdir "$recoverydir" 2>/dev/null; then
        (
          cleanup_cache_recovery() {
            rm -f "$recoverydir/owner"
            rmdir "$recoverydir" 2>/dev/null || true
          }
          trap cleanup_cache_recovery EXIT
          trap 'exit 130' INT
          trap 'exit 143' TERM
          trap 'exit 129' HUP
          printf '%s %s\n' "$$" "$(date +%s)" > "$recoverydir/owner"

          # Re-read the current owner only after serializing recovery.  A
          # decision made before acquiring recoverydir is never authority to
          # remove the current lock.
          local_now="$(date +%s)"
          local_stale=0
          local_pid=""
          local_timestamp=""
          if [[ -d "$lockdir" ]]; then
            if [[ -f "$owner_file" ]]; then
              read -r local_pid local_timestamp < "$owner_file" || true
              if [[ "$local_pid" =~ ^[0-9]+$ && "$local_timestamp" =~ ^[0-9]+$ ]]; then
                if ! kill -0 "$local_pid" 2>/dev/null; then
                  local_stale=1
                fi
              else
                local_timestamp="$(stat -f '%m' "$owner_file" 2>/dev/null || printf '%s' "$local_now")"
                if (( local_now - local_timestamp >= owner_grace_seconds )); then
                  local_stale=1
                fi
              fi
            else
              local_timestamp="$(stat -f '%m' "$lockdir" 2>/dev/null || printf '%s' "$local_now")"
              if (( local_now - local_timestamp >= owner_grace_seconds )); then
                local_stale=1
              fi
            fi
          fi
          if (( local_stale == 1 )); then
            rm -f "$owner_file" "$lockdir"/.owner.tmp.*
            if rmdir "$lockdir" 2>/dev/null; then
              echo "warn: recovering stale cache lock: $lockdir" >&2
            fi
          fi
        )
      fi
      continue
    fi
    if (( now - started_at >= timeout_seconds )); then
      echo "error: timed out waiting for cache lock after ${timeout_seconds}s: $lockdir" >&2
      return 75
    fi
    sleep 0.1
  done
  printf '%s %s\n' "$$" "$(date +%s)" > "$owner_temporary"
  mv -f "$owner_temporary" "$owner_file"
  (
    cleanup_cache_lock() {
      rm -f "$owner_file" "$owner_temporary"
      rmdir "$lockdir" 2>/dev/null || true
    }
    trap cleanup_cache_lock EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    trap 'exit 129' HUP
    if [[ ! -f "$target" ]]; then
      "$@"
    fi
    if [[ ! -f "$target" ]]; then
      echo "error: cached builder completed without target: $target" >&2
      exit 74
    fi
  )
}

publish_cache_ready_sentinel() {
  local sentinel="$1"
  local temporary="${sentinel}.tmp.$$"
  printf 'validated\n' > "$temporary"
  mv -f "$temporary" "$sentinel"
}

rebuild_mri_atlas_pair_locked() {
  local atlas="$1"
  shift
  local sidecar="${atlas}.json"
  local sentinel="${atlas}.ready"
  # The binary and sidecar are one logical cache artifact.  Revalidate after
  # acquiring the lock because another process may have completed publication
  # while this process was waiting.  Invalid-pair cleanup must never occur
  # outside this critical section: the builder publishes the two files with
  # separate atomic renames, so an unlocked remover could delete the new binary
  # in the narrow interval before its matching sidecar rename.
  if validate_mri_atlas_artifact "$atlas"; then
    publish_cache_ready_sentinel "$sentinel"
    return 0
  fi
  rm -f "$atlas" "$sidecar" "$sentinel"
  "$@"
  if ! validate_mri_atlas_artifact "$atlas"; then
    rm -f "$sentinel"
    echo "error: MRI cache builder produced an invalid binary/sidecar pair: $atlas" >&2
    return 74
  fi
  publish_cache_ready_sentinel "$sentinel"
}

rebuild_grmhd_volume_set_locked() {
  local vol0="$1"
  local vol1="$2"
  local meta="$3"
  local source="$4"
  local mode="$5"
  local report_dir="$6"
  local source_kind="$7"
  local validator="$8"
  shift 8
  local sentinel="${meta}.ready"

  if validate_grmhd_volume_cache_artifact "$vol0" "$vol1" "$meta" "$source" "$mode"; then
    publish_cache_ready_sentinel "$sentinel"
    return 0
  fi
  rm -f "$vol0" "$vol1" "$meta" "$sentinel"
  if [[ -n "$report_dir" ]]; then
    rm -rf "$report_dir"
  fi
  "$@"
  if [[ "$mode" == "native-v2" ]]; then
    "$PYTHON_BIN" "$validator" \
      --source "$source" \
      --meta "$meta" \
      --source-kind "$source_kind" \
      --out-dir "$report_dir" \
      --queries "$GRMHD_NATIVE_ATTEST_QUERIES" \
      --attest-meta
  fi
  if ! validate_grmhd_volume_cache_artifact "$vol0" "$vol1" "$meta" "$source" "$mode"; then
    rm -f "$sentinel"
    echo "error: GRMHD cache builder/attestor produced an invalid artifact set: $meta" >&2
    return 74
  fi
  publish_cache_ready_sentinel "$sentinel"
}

if [[ "${BH_TEST_RUN_CACHED_BUILD:-0}" -eq 1 ]]; then
  if [[ -z "${BH_TEST_CACHE_TARGET:-}" || -z "${BH_TEST_CACHE_BUILDER:-}" ]]; then
    echo "error: cache-lock test hook requires BH_TEST_CACHE_TARGET and BH_TEST_CACHE_BUILDER" >&2
    exit 2
  fi
  run_cached_build "$BH_TEST_CACHE_TARGET" "$BH_TEST_CACHE_BUILDER" "$BH_TEST_CACHE_TARGET"
  exit $?
fi

validate_mri_atlas_artifact() {
  "$PYTHON_BIN" - "$1" "$SCRIPT_DIR/build_shearing_box_atlas.py" <<'PY'
import hashlib
import json
import math
import os
import struct
import sys
from array import array

atlas = os.path.realpath(os.path.expanduser(sys.argv[1]))
active_builder = os.path.realpath(os.path.expanduser(sys.argv[2]))
sidecar = atlas + ".json"
if not os.path.isfile(atlas) or not os.path.isfile(sidecar) or not os.path.isfile(active_builder):
    raise SystemExit(1)
with open(sidecar, "r", encoding="utf-8") as handle:
    metadata = json.load(handle)
if metadata.get("schemaVersion") != 3 or metadata.get("model") != "mri-shearing-box-disk-v1":
    raise SystemExit(1)
if metadata.get("format") != "float4" or metadata.get("channels") != [
    "temperature_multiplier", "mhd_activity", "vr_perturbation", "vphi_scale"
]:
    raise SystemExit(1)
width, height = metadata.get("width"), metadata.get("height")
if type(width) is not int or type(height) is not int or width <= 0 or height <= 0:
    raise SystemExit(1)
if os.path.getsize(atlas) != width * height * 16:
    raise SystemExit(1)
def digest(path):
    result = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()
atlas_hash = metadata.get("atlasSHA256")
source_hash = metadata.get("sourceSHA256")
if not isinstance(atlas_hash, str) or len(atlas_hash) != 64 or digest(atlas) != atlas_hash:
    raise SystemExit(1)
if not isinstance(source_hash, str) or len(source_hash) != 64:
    raise SystemExit(1)
source = metadata.get("source")
if not isinstance(source, str) or not os.path.isabs(source) or not os.path.isfile(source):
    raise SystemExit(1)
if digest(source) != source_hash:
    raise SystemExit(1)
mapping = metadata.get("mapping", {})
if mapping.get("contract") != "axisymmetric-local-moments-v1":
    raise SystemExit(1)
if mapping.get("globalAzimuthalMorphologyApplied") is not False:
    raise SystemExit(1)
if mapping.get("globalFourierPhaseSurrogateApplied") is not False:
    raise SystemExit(1)
if mapping.get("globalShearWindingApplied") is not False:
    raise SystemExit(1)
if "no local-box spatial phase is mapped" not in str(mapping.get("correlationExtentPolicy", "")):
    raise SystemExit(1)
builder = metadata.get("builder", {})
if builder.get("name") != "build_shearing_box_atlas.py":
    raise SystemExit(1)
if builder.get("scriptSHA256") != digest(active_builder):
    raise SystemExit(1)
if not isinstance(builder.get("config"), dict) or not builder["config"]:
    raise SystemExit(1)
if metadata.get("arbitraryNoiseInjected") is not False:
    raise SystemExit(1)
source_class = metadata.get("sourceClass")
if source_class not in {"bootstrap-athena-strat", "external-shearing-box"}:
    raise SystemExit(1)
if metadata.get("scientificPromotion") is not False:
    raise SystemExit(1)
initial = metadata.get("simulationInitialPerturbation")
if not isinstance(initial, dict) or not isinstance(initial.get("type"), str):
    raise SystemExit(1)
if source_class == "bootstrap-athena-strat":
    if metadata.get("scientificLabel") != "preview/bootstrap; Maxwell-stress axisymmetric statistics only; no radiative Teff or global MRI morphology":
        raise SystemExit(1)
    if initial != {
        "type": "official-strat-random-density-velocity",
        "amp": 0.025,
        "ipert": 1,
        "seedRule": "-1-meshblock_gid",
        "deterministic": True,
    }:
        raise SystemExit(1)
elif not str(metadata.get("scientificLabel", "")).startswith("external data-backed shearing-box;"):
    raise SystemExit(1)
interpretation = metadata.get("sourceInterpretation", {})
if interpretation.get("activityIsTeff") is not False or interpretation.get("globalMorphologyProvided") is not False:
    raise SystemExit(1)
if (interpretation.get("radiativePhotosphere") is True) != (interpretation.get("temperatureIsTeff") is True):
    raise SystemExit(1)
certified_radiative_teff = (
    source_class == "external-shearing-box"
    and interpretation.get("radiativePhotosphere") is True
    and interpretation.get("temperatureIsTeff") is True
    and bool(str(interpretation.get("temperatureUnits", "")).strip())
)
if interpretation.get("temperatureIsTeff") is True and not certified_radiative_teff:
    raise SystemExit(1)
if not isinstance(interpretation.get("activity"), str):
    raise SystemExit(1)
if source_class == "bootstrap-athena-strat":
    if interpretation.get("radiativePhotosphere") is not False or interpretation.get("temperatureIsTeff") is not False:
        raise SystemExit(1)
    if interpretation.get("activity") != "positive Maxwell-stress axisymmetric moment diagnostic max(-Bx*By,0)":
        raise SystemExit(1)
values = array("f")
with open(atlas, "rb") as handle:
    values.fromfile(handle, width * height * 4)
first = tuple(values[:4])
if not all(math.isfinite(value) for value in first):
    raise SystemExit(1)
if first[1] < 0.0 or first[1] > 1.0 or first[2] != 0.0 or first[3] != 1.0:
    raise SystemExit(1)
first_temperature_bits = struct.pack("=f", first[0])
for index in range(0, len(values), 4):
    pixel = tuple(values[index:index + 4])
    if not all(math.isfinite(value) for value in pixel):
        raise SystemExit(1)
    if (
        pixel[1] != first[1]
        or pixel[2] != 0.0
        or math.copysign(1.0, pixel[2]) < 0.0
        or pixel[3] != 1.0
    ):
        raise SystemExit(1)
    if struct.pack("=f", pixel[0]) != first_temperature_bits:
        raise SystemExit(1)
    if certified_radiative_teff:
        if pixel[0] < 0.65 or pixel[0] > 1.80:
            raise SystemExit(1)
    elif pixel[0] != 1.0:
        raise SystemExit(1)
PY
}

if [[ "${BH_TEST_RUN_CACHED_MRI_PAIR:-0}" -eq 1 ]]; then
  if [[ -z "${BH_TEST_CACHE_TARGET:-}" || -z "${BH_TEST_CACHE_BUILDER:-}" ]]; then
    echo "error: MRI pair cache-lock test hook requires BH_TEST_CACHE_TARGET and BH_TEST_CACHE_BUILDER" >&2
    exit 2
  fi
  if validate_mri_atlas_artifact "$BH_TEST_CACHE_TARGET"; then
    exit 0
  fi
  rm -f "${BH_TEST_CACHE_TARGET}.ready"
  run_cached_build \
    "${BH_TEST_CACHE_TARGET}.ready" \
    rebuild_mri_atlas_pair_locked \
    "$BH_TEST_CACHE_TARGET" \
    "$BH_TEST_CACHE_BUILDER" \
    "$BH_TEST_CACHE_TARGET"
  exit $?
fi

# Migrate old hidden ETA history path to the new visible default path.
if [[ -z "${BH_ETA_HISTORY:-}" && -f "$ETA_HISTORY_OLD" && ! -f "$ETA_HISTORY" ]]; then
  mv "$ETA_HISTORY_OLD" "$ETA_HISTORY" 2>/dev/null || cp "$ETA_HISTORY_OLD" "$ETA_HISTORY"
fi

log_section() {
  printf "\n== %s ==\n" "$1"
}

log_item() {
  printf "  %-16s %s\n" "$1" "$2"
}

to_gib() {
  awk -v b="$1" 'BEGIN { printf "%.1f", b / 1073741824.0 }'
}

normalize_dash() {
  local s="$1"
  s="${s/#—/--}"
  s="${s/#–/--}"
  s="${s/#−/--}"
  printf '%s' "$s"
}

need_value() {
  local key="$1"
  if [[ "$#" -lt 2 || -z "${2:-}" ]]; then
    echo "missing value for $key" >&2
    exit 2
  fi
}

science_certification_error() {
  echo "error: paper-grade science certification rejects $1" >&2
  echo "       certification is independent of --presentation; use ordinary --presentation scientific for an uncertified linear audit." >&2
  exit 2
}

validate_paper_grade_raw_cli() {
  "$PYTHON_BIN" - "$CONFIGURATION" "${ORIGINAL_CLI_ARGS[@]}" <<'PY'
import math
import os
from pathlib import Path
import stat
import sys

configuration = sys.argv[1]
raw_args = sys.argv[2:]

def normalize(value: str) -> str:
    for source in ("—", "–", "−"):
        if value.startswith(source):
            return "--" + value[len(source):]
    return value

value_flags = {
    "--science-certification",
    "--promotion-ledger",
    "--science-evidence-signature",
    "--claim-profile",
    "--source-model",
    "--quality",
    "--presentation",
    "--look",
    "--exposure-mode",
    "--exposure-ev",
    "--metric", "--spin",
    "--h",
    "--max-steps",
    "--kerr-substeps",
    "--kerr-tol",
    "--kerr-escape-mult",
    "--rcp",
    "--camX",
    "--camY",
    "--camZ",
    "--fov",
    "--roll",
    "--observer-frame",
    "--diskH",
    "--disk-orbital-boost",
    "--disk-orbital-boost-inner",
    "--disk-orbital-boost-outer",
    "--disk-radial-drift",
    "--disk-radial-drift-inner",
    "--disk-radial-drift-outer",
    "--disk-turbulence",
    "--disk-turbulence-inner",
    "--disk-turbulence-outer",
    "--teff-model",
    "--bh-mass",
    "--mdot",
    "--mdot-edd",
    "--eta",
    "--fcol",
    "--r-in",
    "--disk-plunge-floor",
    "--thick-scale",
    "--disk-returning-rad",
    "--disk-precision-texture",
    "--disk-precision-clouds",
    "--disk-cloud-coverage",
    "--disk-cloud-optical-depth",
    "--disk-cloud-porosity",
    "--disk-cloud-aspect",
    "--disk-volume-ks-v1",
    "--thin-limb-law",
    "--disk-cloud-shadow-strength",
    "--disk-rt-steps",
    "--disk-scattering-albedo",
    "--disk-spectral-volume",
    "--visible-mode",
    "--visible-policy",
    "--visible-emission-model",
    "--thin-photosphere",
    "--corona-layer",
    "--disk-polarized-rt",
    "--disk-faraday-rot",
    "--disk-faraday-conv",
    "--grmhd-covariant-transfer",
    "--ray-bundle",
    "--ray-bundle-jacobian",
    "--kerr-radial-scale",
    "--kerr-azimuth-scale",
    "--kerr-impact-scale",
    "--realism-debug",
    "--background",
    "--dither",
    "--compose-precision",
    "--camera-model",
    "--camera-profile",
    "--camera-psf-sigma",
    "--camera-read-noise",
    "--camera-shot-noise",
    "--camera-flare",
    "--camera-dof-strength",
    "--camera-diffraction",
    "--camera-photon-noise",
    "--motion-blur-samples",
    "--motion-blur-time-lapse",
    "--taa-samples",
    "--width",
    "--height",
    "--output",
    "--collisions-out",
    "--scientific-master-out",
}
switch_flags = {"--paper-grade", "--no-build"}
allowed = value_flags | switch_flags
values: dict[str, list[str]] = {key: [] for key in value_flags}
counts = {key: 0 for key in allowed}
i = 0
while i < len(raw_args):
    key = normalize(raw_args[i])
    if key not in allowed:
        raise SystemExit(
            "paper-grade admission forbids argument "
            f"{raw_args[i]!r}; no source, GRMHD, MRI, surrogate, observer, "
            "returning-radiation, camera, cinematic, debug, or legacy override "
            "may bypass the signed resolved configuration"
        )
    counts[key] += 1
    if key in value_flags:
        if i + 1 >= len(raw_args) or raw_args[i + 1] == "":
            raise SystemExit(f"missing value for {key}")
        values[key].append(raw_args[i + 1])
        i += 2
    else:
        i += 1

certification_count = counts["--science-certification"] + counts["--paper-grade"]
if certification_count != 1:
    raise SystemExit(
        "--science-certification paper-grade and --paper-grade are mutually "
        "exclusive single-use selectors"
    )
if counts["--science-certification"] == 1:
    if values["--science-certification"][0].lower() != "paper-grade":
        raise SystemExit("--science-certification must be paper-grade in this gate")

single_required = (
    "--no-build",
    "--claim-profile",
    "--source-model",
    "--quality",
    "--presentation",
    "--look",
    "--exposure-mode",
    "--exposure-ev",
    "--metric",
    "--spin",
    "--h",
    "--max-steps",
    "--kerr-substeps",
    "--kerr-tol",
    "--kerr-escape-mult",
    "--rcp",
    "--camX",
    "--camY",
    "--camZ",
    "--fov",
    "--roll",
    "--observer-frame",
    "--diskH",
    "--disk-orbital-boost",
    "--disk-orbital-boost-inner",
    "--disk-orbital-boost-outer",
    "--disk-radial-drift",
    "--disk-radial-drift-inner",
    "--disk-radial-drift-outer",
    "--disk-turbulence",
    "--disk-turbulence-inner",
    "--disk-turbulence-outer",
    "--teff-model",
    "--bh-mass",
    "--mdot",
    "--mdot-edd",
    "--eta",
    "--fcol",
    "--r-in",
    "--disk-plunge-floor",
    "--thick-scale",
    "--disk-returning-rad",
    "--disk-precision-texture",
    "--disk-precision-clouds",
    "--disk-cloud-coverage",
    "--disk-cloud-optical-depth",
    "--disk-cloud-porosity",
    "--disk-cloud-aspect",
    "--disk-volume-ks-v1",
    "--thin-limb-law",
    "--disk-cloud-shadow-strength",
    "--disk-rt-steps",
    "--disk-scattering-albedo",
    "--disk-spectral-volume",
    "--visible-mode",
    "--visible-policy",
    "--visible-emission-model",
    "--thin-photosphere",
    "--corona-layer",
    "--disk-polarized-rt",
    "--disk-faraday-rot",
    "--disk-faraday-conv",
    "--grmhd-covariant-transfer",
    "--ray-bundle",
    "--ray-bundle-jacobian",
    "--kerr-radial-scale",
    "--kerr-azimuth-scale",
    "--kerr-impact-scale",
    "--realism-debug",
    "--background",
    "--dither",
    "--compose-precision",
    "--camera-model",
    "--camera-profile",
    "--camera-psf-sigma",
    "--camera-read-noise",
    "--camera-shot-noise",
    "--camera-flare",
    "--camera-dof-strength",
    "--camera-diffraction",
    "--camera-photon-noise",
    "--motion-blur-samples",
    "--motion-blur-time-lapse",
    "--taa-samples",
    "--width",
    "--height",
    "--output",
    "--collisions-out",
    "--scientific-master-out",
)
for key in single_required:
    if counts[key] != 1:
        raise SystemExit(f"{key} must be explicitly supplied exactly once")
for key in ("--promotion-ledger", "--science-evidence-signature"):
    if counts[key] > 1:
        raise SystemExit(f"{key} may be supplied at most once")
if counts["--promotion-ledger"] != counts["--science-evidence-signature"]:
    raise SystemExit(
        "custom promotion selection requires both --promotion-ledger and "
        "--science-evidence-signature; omit both to use the pinned default"
    )

exact_values = {
    "--claim-profile": "analytic-thin-schwarzschild-static-v1",
    "--source-model": "thin-disk-visible-reference",
    "--quality": "preview",
    "--presentation": "scientific",
    "--look": "linear",
    "--exposure-mode": "fixed",
    "--metric": "schwarzschild",
    "--observer-frame": "static",
    "--teff-model": "nt",
    "--visible-policy": "physical",
    "--visible-emission-model": "blackbody",
    "--camera-model": "ideal",
    "--camera-profile": "ideal",
    "--compose-precision": "precise",
    "--background": "off",
}
for key, expected in exact_values.items():
    if values[key][0].lower() != expected:
        raise SystemExit(f"{key} must be exactly {expected}")

def finite_number(key: str) -> float:
    try:
        value = float(values[key][0])
    except ValueError as error:
        raise SystemExit(f"{key} must be a finite number") from error
    if not math.isfinite(value):
        raise SystemExit(f"{key} must be a finite number")
    return value

if finite_number("--exposure-ev") != 0.0:
    raise SystemExit("--exposure-ev must be exactly zero")
if finite_number("--spin") != 0.0:
    raise SystemExit("--spin must be exactly zero")
h_value = finite_number("--h")
if not 1.0e-6 <= h_value <= 0.05:
    raise SystemExit("--h must be within [1e-6, 0.05]")
max_steps_value = finite_number("--max-steps")
if not max_steps_value.is_integer() or not 256 <= max_steps_value <= 10_000_000:
    raise SystemExit("--max-steps must be an integer within [256, 10000000]")
kerr_substeps_value = finite_number("--kerr-substeps")
if not kerr_substeps_value.is_integer() or not 1 <= kerr_substeps_value <= 8:
    raise SystemExit("--kerr-substeps must be an integer within [1, 8]")
kerr_tol_value = finite_number("--kerr-tol")
if not 1.0e-10 <= kerr_tol_value <= 1.0e-3:
    raise SystemExit("--kerr-tol must be within [1e-10, 1e-3]")
kerr_escape_value = finite_number("--kerr-escape-mult")
if not 1.0 <= kerr_escape_value <= 100.0:
    raise SystemExit("--kerr-escape-mult must be within [1, 100]")
rcp_value = finite_number("--rcp")
if not 3.0 < rcp_value <= 1.0e4:
    raise SystemExit("--rcp must be within (3, 10000]")
camera_components = [finite_number(key) for key in ("--camX", "--camY", "--camZ")]
if math.sqrt(sum(value * value for value in camera_components)) <= rcp_value:
    raise SystemExit("paper-grade static camera must be outside --rcp")
fov_value = finite_number("--fov")
if not 0.0 < fov_value < 180.0:
    raise SystemExit("--fov must be within (0, 180)")
finite_number("--roll")

mass_kg = finite_number("--bh-mass")
if not 1.0e20 <= mass_kg <= 1.0e38:
    raise SystemExit("--bh-mass must be within [1e20, 1e38] kg")
mdot_edd = finite_number("--mdot-edd")
if not 0.0 < mdot_edd <= 0.3:
    raise SystemExit("--mdot-edd must be within (0, 0.3]")
eta = finite_number("--eta")
schwarzschild_eta = 1.0 - math.sqrt(8.0 / 9.0)
if abs(eta - schwarzschild_eta) > 1.0e-9 * max(abs(eta), abs(schwarzschild_eta), 1.0):
    raise SystemExit("--eta must equal the Schwarzschild ISCO efficiency 1-sqrt(8/9)")
mdot = finite_number("--mdot")
expected_mdot = (
    mdot_edd * 4.0 * math.pi * 6.67430e-11 * mass_kg
    / (eta * 0.04 * 299_792_458.0)
)
if mdot <= 0.0 or abs(mdot - expected_mdot) > 1.0e-6 * max(abs(mdot), abs(expected_mdot), 1.0):
    raise SystemExit(
        "--mdot must match mdotEdd*4*pi*G*M/(eta*0.04*c) within 1e-6 relative"
    )
for key in (
    "--diskH",
    "--disk-radial-drift",
    "--disk-radial-drift-inner",
    "--disk-radial-drift-outer",
    "--disk-turbulence",
    "--disk-turbulence-inner",
    "--disk-turbulence-outer",
    "--r-in",
    "--disk-plunge-floor",
    "--disk-returning-rad",
    "--disk-precision-texture",
    "--disk-cloud-coverage",
    "--disk-cloud-optical-depth",
    "--disk-cloud-porosity",
    "--disk-cloud-aspect",
    "--disk-volume-ks-v1",
    "--thin-limb-law",
    "--disk-cloud-shadow-strength",
    "--disk-rt-steps",
    "--disk-scattering-albedo",
    "--disk-faraday-rot",
    "--disk-faraday-conv",
    "--realism-debug",
    "--dither",
    "--camera-psf-sigma",
    "--camera-read-noise",
    "--camera-shot-noise",
    "--camera-flare",
    "--camera-dof-strength",
    "--camera-diffraction",
):
    if finite_number(key) != 0.0:
        raise SystemExit(f"{key} must be exactly zero")
for key in (
    "--disk-orbital-boost",
    "--disk-orbital-boost-inner",
    "--disk-orbital-boost-outer",
    "--fcol",
    "--thick-scale",
    "--kerr-radial-scale",
    "--kerr-azimuth-scale",
    "--kerr-impact-scale",
    "--motion-blur-samples",
    "--motion-blur-time-lapse",
    "--taa-samples",
):
    if finite_number(key) != 1.0:
        raise SystemExit(f"{key} must be exactly one")
off_values = {
    "--disk-precision-clouds",
    "--disk-spectral-volume",
    "--visible-mode",
    "--thin-photosphere",
    "--corona-layer",
    "--disk-polarized-rt",
    "--grmhd-covariant-transfer",
    "--ray-bundle",
    "--ray-bundle-jacobian",
    "--camera-photon-noise",
}
for key in off_values:
    if values[key][0].lower() not in {"off", "false", "no", "0"}:
        raise SystemExit(f"{key} must be explicitly off")
for key in ("--width", "--height"):
    value = values[key][0]
    if not value.isascii() or not value.isdigit() or int(value) <= 0:
        raise SystemExit(f"{key} must be a positive decimal integer")

if configuration != "Release":
    raise SystemExit(
        "paper-grade admission requires BH_BUILD_CONFIGURATION=Release; "
        "Debug and PreviewRelease are forbidden"
    )

def reject_symlink_components(path: Path, *, allow_missing_leaf: bool) -> None:
    current = Path(path.anchor)
    for index, part in enumerate(path.parts[1:], start=1):
        current = current / part
        try:
            mode = current.lstat().st_mode
        except FileNotFoundError:
            if allow_missing_leaf and index == len(path.parts) - 1:
                return
            raise SystemExit(f"path component does not exist: {current}")
        if stat.S_ISLNK(mode):
            raise SystemExit(f"symlink path component is forbidden: {current}")

def safe_input_path(key: str) -> None:
    path = Path(values[key][0])
    if not path.is_absolute() or ".." in path.parts:
        raise SystemExit(f"{key} must be an absolute traversal-free path")
    reject_symlink_components(path, allow_missing_leaf=False)
    info = path.stat()
    if not stat.S_ISREG(info.st_mode):
        raise SystemExit(f"{key} must name a regular file")
    if info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise SystemExit(f"{key} must be current-account owned and not group/world writable")

if counts["--promotion-ledger"] == 1:
    safe_input_path("--promotion-ledger")
    safe_input_path("--science-evidence-signature")

output_paths: list[Path] = []
for key in ("--output", "--collisions-out", "--scientific-master-out"):
    path = Path(values[key][0])
    if not path.is_absolute() or ".." in path.parts:
        raise SystemExit(f"{key} must be an absolute traversal-free path")
    reject_symlink_components(path, allow_missing_leaf=True)
    if path.exists():
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
            raise SystemExit(f"{key} existing destination is unsafe")
    output_paths.append(path)
if len(set(output_paths)) != len(output_paths):
    raise SystemExit("paper-grade output, collision64, and HDR32 paths must be distinct")
PY
}

validate_science_certification_request() {
  case "$SCIENCE_CERTIFICATION_VALUE" in
    none|"")
      if [[ "$PROMOTION_LEDGER_COUNT" -ne 0 \
            || "$SCIENCE_EVIDENCE_SIGNATURE_COUNT" -ne 0 \
            || "$CLAIM_PROFILE_COUNT" -ne 0 ]]; then
        science_certification_error \
          "ledger/signature/claim flags without --science-certification paper-grade"
      fi
      return 0
      ;;
    paper-grade)
      ;;
    *)
      science_certification_error \
        "--science-certification=$SCIENCE_CERTIFICATION_VALUE (expected none or paper-grade)"
      ;;
  esac

  if ! validate_paper_grade_raw_cli; then
    science_certification_error "the explicit fail-closed CLI policy"
  fi

  local validator="$ROOT_DIR/scripts/validate_scientific_promotion_ledger.py"
  [[ -f "$validator" && ! -L "$validator" ]] \
    || science_certification_error "missing non-symlink ledger validator: $validator"
  local validate_cmd=(
    "$PYTHON_BIN" "$validator"
    --claim-profile "$CLAIM_PROFILE_VALUE"
    --require-promoted
    --verify-artifacts
    --source-root "$ROOT_DIR"
    --json
  )
  if [[ "$PROMOTION_LEDGER_COUNT" -eq 1 ]]; then
    validate_cmd+=(
      --ledger "$PROMOTION_LEDGER_PATH"
      --signature "$SCIENCE_EVIDENCE_SIGNATURE_PATH"
    )
  else
    validate_cmd+=(--default)
  fi

  if ! SCIENCE_LEDGER_VALIDATION_JSON="$("${validate_cmd[@]}")"; then
    local validation_error=""
    validation_error="$(
      "$PYTHON_BIN" -c \
        'import json,sys; print(json.loads(sys.stdin.read()).get("error","ledger validation failed"))' \
        <<<"$SCIENCE_LEDGER_VALIDATION_JSON" 2>/dev/null || true
    )"
    [[ -n "$validation_error" ]] || validation_error="ledger validation failed"
    science_certification_error "$validation_error"
  fi

  SCIENCE_CERTIFIED_BIN_PATH="$(
    "$PYTHON_BIN" -c \
      'import json,sys; print(json.loads(sys.stdin.read())["productExecutablePath"])' \
      <<<"$SCIENCE_LEDGER_VALIDATION_JSON"
  )"
  PROMOTION_LEDGER_PATH="$(
    "$PYTHON_BIN" -c \
      'import json,sys; print(json.loads(sys.stdin.read())["ledgerPath"])' \
      <<<"$SCIENCE_LEDGER_VALIDATION_JSON"
  )"
  SCIENCE_EVIDENCE_SIGNATURE_PATH="$(
    "$PYTHON_BIN" -c \
      'import json,sys; print(json.loads(sys.stdin.read())["signaturePath"])' \
      <<<"$SCIENCE_LEDGER_VALIDATION_JSON"
  )"
  [[ -n "$SCIENCE_CERTIFIED_BIN_PATH" \
      && -n "$PROMOTION_LEDGER_PATH" \
      && -n "$SCIENCE_EVIDENCE_SIGNATURE_PATH" ]] \
    || science_certification_error "an incomplete promoted ledger result"

  # These four values are the complete authority handoff.  No source model,
  # GRMHD mode, MRI atlas, or presentation fallback is synthesized here.
  SWIFT_ARGS+=(
    --science-certification paper-grade
    --promotion-ledger "$PROMOTION_LEDGER_PATH"
    --science-evidence-signature "$SCIENCE_EVIDENCE_SIGNATURE_PATH"
    --claim-profile "$CLAIM_PROFILE_VALUE"
  )
}

swift_arg_present() {
  local key="$1"
  local item=""
  [[ "${#SWIFT_ARGS[@]}" -gt 0 ]] || return 1
  for item in "${SWIFT_ARGS[@]}"; do
    if [[ "$item" == "$key" ]]; then
      return 0
    fi
  done
  return 1
}

swift_arg_value_or_default() {
  local key="$1"
  local result="$2"
  local i=0
  while [[ "$i" -lt "${#SWIFT_ARGS[@]}" ]]; do
    if [[ "${SWIFT_ARGS[$i]}" == "$key" && $((i + 1)) -lt "${#SWIFT_ARGS[@]}" ]]; then
      result="${SWIFT_ARGS[$((i + 1))]}"
      i=$((i + 2))
    else
      i=$((i + 1))
    fi
  done
  printf '%s' "$result"
}

append_swift_default() {
  local key="$1"
  local value="$2"
  if ! swift_arg_present "$key"; then
    SWIFT_ARGS+=("$key" "$value")
  fi
}

mri_profile_requested() {
  local i=0
  local value=""
  while [[ "$i" -lt "${#SWIFT_ARGS[@]}" ]]; do
    if [[ "${SWIFT_ARGS[$i]}" == "--realism-profile" \
          && $((i + 1)) -lt "${#SWIFT_ARGS[@]}" ]]; then
      value="$(printf '%s' "${SWIFT_ARGS[$((i + 1))]}" | tr '[:upper:]' '[:lower:]')"
      case "$value" in
        mri-shearing-box-data-v1|mri-shearing-box-data|mri-data-only)
          return 0
          ;;
      esac
      i=$((i + 2))
    else
      i=$((i + 1))
    fi
  done
  return 1
}

mri_source_requested() {
  if [[ "$MRI_SOURCE_CONTRACT" -eq 1 ]]; then
    return 0
  fi
  if [[ "$SOURCE_MODEL_SET" -eq 1 \
        && "$(canonical_source_model "$SOURCE_MODEL_VALUE")" == "mri-shearing-box-disk-v1" ]]; then
    return 0
  fi
  case "$SCIENCE_REGIME_VALUE" in
    mri-shearing-box-disk-v1|mri-shearing-box-disk|mri-shearing-box|shearing-box-disk)
      return 0
      ;;
  esac
  mri_profile_requested
}

# Source-model, legacy science-regime, and the low-level profile token are
# three public entrances to the same scientific source. Canonicalize them once
# before defaults are applied, reject mixed identities, and carry one boolean
# through every builder/cache/artifact branch. Otherwise a direct profile-7 or
# science-regime invocation can bypass schema-v3 provenance and relabel an
# arbitrary float4 atlas as MRI.
canonicalize_mri_source_identity() {
  mri_source_requested || return 0

  if [[ "$SOURCE_MODEL_SET" -eq 1 \
        && "$(canonical_source_model "$SOURCE_MODEL_VALUE")" != "mri-shearing-box-disk-v1" ]]; then
    mri_contract_error "--source-model=$SOURCE_MODEL_VALUE conflicts with the MRI profile/regime"
  fi
  if [[ "$SCIENCE_REGIME_SET" -eq 1 ]]; then
    case "$SCIENCE_REGIME_VALUE" in
      mri-shearing-box-disk-v1|mri-shearing-box-disk|mri-shearing-box|shearing-box-disk)
        ;;
      *)
        mri_contract_error "--science-regime=$SCIENCE_REGIME_VALUE conflicts with the MRI source/profile"
        ;;
    esac
  fi

  MRI_SOURCE_CONTRACT=1
  SOURCE_MODEL_VALUE="mri-shearing-box-disk-v1"
  SOURCE_MODEL_SET=1
  SCIENCE_REGIME_VALUE="mri-shearing-box-disk-v1"
  SCIENCE_REGIME_SET=1
}

mri_contract_error() {
  echo "error: mri-shearing-box-disk-v1 source contract rejects $1" >&2
  echo "       profile 7 is data-only: use --realism-profile mri-shearing-box-data-v1, --disk-model atlas, and neutral atlas controls." >&2
  exit 2
}

mri_require_allowed_arg() {
  local key="$1"
  shift
  local i=0
  local value=""
  local allowed=""
  while [[ "$i" -lt "${#SWIFT_ARGS[@]}" ]]; do
    if [[ "${SWIFT_ARGS[$i]}" == "$key" && $((i + 1)) -lt "${#SWIFT_ARGS[@]}" ]]; then
      value="$(printf '%s' "${SWIFT_ARGS[$((i + 1))]}" | tr '[:upper:]' '[:lower:]')"
      local matched=0
      for allowed in "$@"; do
        if [[ "$value" == "$allowed" ]]; then
          matched=1
          break
        fi
      done
      if [[ "$matched" -ne 1 ]]; then
        mri_contract_error "$key=${SWIFT_ARGS[$((i + 1))]}"
      fi
      i=$((i + 2))
    else
      i=$((i + 1))
    fi
  done
}

mri_require_neutral_number() {
  local key="$1"
  local expected="$2"
  local i=0
  local value=""
  while [[ "$i" -lt "${#SWIFT_ARGS[@]}" ]]; do
    if [[ "${SWIFT_ARGS[$i]}" == "$key" && $((i + 1)) -lt "${#SWIFT_ARGS[@]}" ]]; then
      value="${SWIFT_ARGS[$((i + 1))]}"
      if [[ ! "$value" =~ ^[+-]?([0-9]+([.][0-9]*)?|[.][0-9]+)([eE][+-]?[0-9]+)?$ ]] \
        || ! awk -v x="$value" -v expected="$expected" \
          'BEGIN { delta=x-expected; if (delta < 0) delta=-delta; exit !(delta <= 1.0e-12) }'; then
        mri_contract_error "$key=$value (required neutral value: $expected)"
      fi
      SWIFT_ARGS[$((i + 1))]="$expected"
      i=$((i + 2))
    else
      i=$((i + 1))
    fi
  done
}

mri_require_off_switch() {
  local key="$1"
  local canonical="$2"
  local i=0
  local value=""
  while [[ "$i" -lt "${#SWIFT_ARGS[@]}" ]]; do
    if [[ "${SWIFT_ARGS[$i]}" == "$key" && $((i + 1)) -lt "${#SWIFT_ARGS[@]}" ]]; then
      value="$(printf '%s' "${SWIFT_ARGS[$((i + 1))]}" | tr '[:upper:]' '[:lower:]')"
      case "$value" in
        off|false|no|0|0.0)
          SWIFT_ARGS[$((i + 1))]="$canonical"
          ;;
        *)
          mri_contract_error "$key=${SWIFT_ARGS[$((i + 1))]} (required neutral/off value)"
          ;;
      esac
      i=$((i + 2))
    else
      i=$((i + 1))
    fi
  done
}

mri_reject_explicit_arg() {
  local key="$1"
  if swift_arg_present "$key"; then
    mri_contract_error "$key (procedural source control is outside the MRI data contract)"
  fi
}

validate_mri_source_contract() {
  mri_source_requested || return 0

  mri_require_allowed_arg --realism-profile \
    mri-shearing-box-data-v1 mri-shearing-box-data mri-data-only
  mri_require_allowed_arg --disk-model atlas
  mri_require_allowed_arg --teff-model \
    grmhd-hybrid grmhd state state-driven
  mri_require_allowed_arg --disk-mode thin
  mri_require_allowed_arg --disk-physics-mode thin
  mri_require_allowed_arg --disk-physics legacy off default
  mri_require_allowed_arg --visible-emission-model blackbody
  mri_require_allowed_arg --visible-policy physical
  mri_require_allowed_arg --thermal-transfer-mode auto

  # Atlas values may be stated explicitly, but only their contract-neutral
  # values are admissible. The schema-v3 sidecar owns dimensions/radial mapping.
  mri_require_neutral_number --disk-atlas-density-blend 1.0
  mri_require_neutral_number --disk-atlas-temp-scale 1.0
  mri_require_neutral_number --disk-atlas-vr-scale 0.0
  mri_require_neutral_number --disk-atlas-vphi-scale 1.0

  # These controls synthesize unresolved structure instead of consuming HDF5
  # evidence. Explicit neutral values remain reproducible no-ops.
  mri_require_neutral_number --disk-turbulence 0.0
  mri_require_neutral_number --disk-turbulence-inner 0.0
  mri_require_neutral_number --disk-turbulence-outer 0.0
  mri_require_neutral_number --disk-precision-texture 0.0
  mri_require_off_switch --disk-precision-clouds 0
  mri_require_off_switch --disk-spectral-volume off
  mri_require_off_switch --visible-mode off
  mri_require_off_switch --thin-photosphere off
  mri_require_off_switch --corona-layer off
  mri_require_neutral_number --disk-cloud-coverage 0.0
  mri_require_neutral_number --disk-cloud-optical-depth 0.0
  mri_require_neutral_number --disk-cloud-porosity 0.0
  mri_require_neutral_number --disk-cloud-shadow-strength 0.0
  mri_require_neutral_number --pcd-spiral-amp 0.0
  mri_require_neutral_number --pcd-clump-contrast 0.0
  mri_require_neutral_number --pcd-hot-crescent 0.0

  mri_reject_explicit_arg --pcd-density-exp
  mri_reject_explicit_arg --pcd-emissivity-scale
  mri_reject_explicit_arg --pcd-opacity-scale
  mri_reject_explicit_arg --pcd-seed
  mri_reject_explicit_arg --pcd-structure-scale
  mri_reject_explicit_arg --pcd-spiral-pitch
  mri_reject_explicit_arg --disk-flow-step
  mri_reject_explicit_arg --disk-flow-steps
  if [[ "$DISK_HDF5_FLOW" -eq 1 ]]; then
    mri_contract_error "--disk-hdf5-flow (direct flow bridge is not profile 7)"
  fi
  if [[ -n "$DISK_PHYSICS_MODE_VALUE" && "$DISK_PHYSICS_MODE_VALUE" != "thin" ]]; then
    mri_contract_error "non-thin disk physics mode: $DISK_PHYSICS_MODE_VALUE"
  fi
  if [[ "$DISK_REPR_SET" -eq 1 && "$DISK_REPR_VALUE" != "2d" ]]; then
    mri_contract_error "--disk-repr=$DISK_REPR_VALUE (profile 7 is a 2D atlas source)"
  fi
  if [[ "$DISK_VOLUME_REQUESTED" -eq 1 || "$DISK_VOLUME_SET" -eq 1 \
        || "$DISK_VOL0_SET" -eq 1 || "$DISK_VOL1_SET" -eq 1 || "$DISK_META_SET" -eq 1 ]]; then
    mri_contract_error "volume/precision source input (profile 7 accepts only the schema-v3 surface atlas)"
  fi

  # Canonicalize aliases and duplicate occurrences after every explicit copy
  # has passed admission.
  set_swift_arg_value --realism-profile "mri-shearing-box-data-v1"
  set_swift_arg_value --disk-model "atlas"
  set_swift_arg_value --teff-model "grmhd-hybrid"
}

# Replace every occurrence, rather than appending a later override.  The Swift
# parser intentionally accepts repeated CLI keys for legacy reproduction, and
# not every reader resolves them in the same direction.  Scientific source
# admission therefore normalizes all copies of an inert/forbidden control.
set_swift_arg_value() {
  local key="$1"
  local value="$2"
  local found=0
  local i=0
  while [[ "$i" -lt "${#SWIFT_ARGS[@]}" ]]; do
    if [[ "${SWIFT_ARGS[$i]}" == "$key" && $((i + 1)) -lt "${#SWIFT_ARGS[@]}" ]]; then
      SWIFT_ARGS[$((i + 1))]="$value"
      found=1
      i=$((i + 2))
    else
      i=$((i + 1))
    fi
  done
  if [[ "$found" -eq 0 ]]; then
    SWIFT_ARGS+=("$key" "$value")
  fi
}

append_shared_default() {
  local key="$1"
  local value="$2"
  if ! swift_arg_present "$key"; then
    SWIFT_ARGS+=("$key" "$value")
    PY_ARGS+=("$key" "$value")
  fi
}

set_look_arg() {
  local look="$1"
  SWIFT_ARGS+=(--look "$look")
  PY_ARGS+=(--look "$look")
  LOOK_SET=1
  LOOK_VALUE="$look"
}

remove_look_args() {
  local filtered=()
  local i=0
  while [[ "$i" -lt "${#SWIFT_ARGS[@]}" ]]; do
    if [[ "${SWIFT_ARGS[$i]}" == "--look" ]]; then
      i=$((i + 2))
    else
      filtered+=("${SWIFT_ARGS[$i]}")
      i=$((i + 1))
    fi
  done
  if [[ "${#filtered[@]}" -eq 0 ]]; then
    SWIFT_ARGS=()
  else
    SWIFT_ARGS=("${filtered[@]}")
  fi

  filtered=()
  i=0
  while [[ "$i" -lt "${#PY_ARGS[@]}" ]]; do
    if [[ "${PY_ARGS[$i]}" == "--look" ]]; then
      i=$((i + 2))
    else
      filtered+=("${PY_ARGS[$i]}")
      i=$((i + 1))
    fi
  done
  if [[ "${#filtered[@]}" -eq 0 ]]; then
    PY_ARGS=()
  else
    PY_ARGS=("${filtered[@]}")
  fi
  LOOK_SET=0
  LOOK_VALUE=""
}

force_scientific_presentation_look_if_needed() {
  if [[ "$LOOK_USER_SET" -ne 0 ]]; then
    return 0
  fi
  if presentation_mode_is_scientific; then
    remove_look_args
    set_look_arg "linear"
  fi
}

canonical_disk_model() {
  local model="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
  case "$model" in
    flow|procedural|legacy|noise)
      printf 'flow'
      ;;
    perlin)
      printf 'perlin'
      ;;
    legacy-feb24|legacy-raw|legacy-raw-perlin|raw-perlin|feb24|legacy-582|legacy-ea08066)
      printf 'legacy-feb24'
      ;;
    perlin-classic|perlin-f552|legacy-f552|flow-f552|cloud-f552|procedural-f552|f552)
      printf 'legacy-f552'
      ;;
    legacy-periodic-thin|periodic-thin|legacy-936|legacy-cinema-thin)
      printf 'legacy-periodic-thin'
      ;;
    perlin-ec7|perlin-legacy|legacy-ec7|ec7)
      printf 'perlin-ec7'
      ;;
    atlas|grmhd-atlas|legacy-grmhd-atlas|legacy-hdf5-atlas|hdf5-atlas)
      printf 'atlas'
      ;;
    auto|"")
      printf 'auto'
      ;;
    *)
      printf '%s' "$model"
      ;;
  esac
}

canonical_disk_mode() {
  local mode="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
  case "$mode" in
    thin|nt|strict)
      printf 'thin'
      ;;
    thick|plasma|riaf)
      printf 'thick'
      ;;
    precision|analysis|pt|auto|unified|adaptive|smart|"")
      printf 'precision'
      ;;
    grmhd|rt|volume-rt)
      printf 'grmhd'
      ;;
    *)
      printf '%s' "$mode"
      ;;
  esac
}

# Map optional profile override to legacy internal disk mode groups used by the
# shell pipeline decisions (flow/atlas/volume bridge), while preserving the raw
# profile token for Swift.
canonical_disk_physics_mode() {
  local mode="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
  case "$mode" in
    legacy|off|default)
      printf 'thin'
      ;;
    thin|thinnt|nt|novikov-thorne|novikov_thorne|precision)
      printf 'precision'
      ;;
    thick|plasma|riaf-thick)
      printf 'thick'
      ;;
    eht|eht-riaf|riaf|grmhd|rt|volume-rt|cinematic)
      printf 'grmhd'
      ;;
    *)
      printf '%s' "$mode"
      ;;
  esac
}

set_default_disk_mode() {
  local mode="$1"
  if [[ "$DISK_MODE_ARG_PRESENT" -eq 0 ]]; then
    DISK_PHYSICS_MODE_VALUE="$mode"
    DISK_MODE_ARG_PRESENT=1
    SWIFT_ARGS+=(--disk-mode "$mode")
  fi
}

set_default_presentation_mode() {
  local mode="$1"
  if [[ "$PRESENTATION_MODE_EXPLICIT" -eq 0 && -z "$PRESENTATION_MODE_VALUE" ]]; then
    PRESENTATION_MODE_VALUE="$mode"
  fi
}

presentation_mode_is_scientific() {
  local mode="$(printf '%s' "$PRESENTATION_MODE_VALUE" | tr '[:upper:]' '[:lower:]')"
  case "$mode" in
    scientific|science|master|camera-raw|camera_raw|raw|raw-like|rawlike)
      return 0
      ;;
    *)
      return 1
      ;;
  esac
}

warn_scientific_source_claim_boundary() {
  presentation_mode_is_scientific || return 0
  case "${SOURCE_MODEL_VALUE:-}" in
    canonical-visible-disk-v1)
      echo "warn: ${PRESENTATION_MODE_VALUE} is a linear audit presentation; canonical-visible-disk-v1 remains a non-bolometric visible surrogate. Use thin-disk-visible-reference for the clean analytic reference." >&2
      ;;
    slim-disk-visible-v1)
      echo "warn: ${PRESENTATION_MODE_VALUE} does not promote slim-disk-visible-v1: this is a parametric-slim-inspired surrogate, not a solved slim-disk or super-Eddington prediction." >&2
      ;;
    volumetric-visible-disk-v1)
      echo "warn: ${PRESENTATION_MODE_VALUE} does not promote volumetric-visible-disk-v1: this is an analytic LTE-gray surrogate, not evolved MRI, hydrostatic structure, exact transfer, or slow-light source evolution." >&2
      ;;
    cinematic-physical-disk-v1|physics-constrained-cinematic-disk-v1|grmhd-surrogate-disk-v1)
      echo "warn: ${PRESENTATION_MODE_VALUE} is a linear audit presentation; ${SOURCE_MODEL_VALUE} remains a surrogate and is not a scientific reference." >&2
      ;;
    mri-shearing-box-disk-v1)
      echo "warn: ${PRESENTATION_MODE_VALUE} does not promote mri-shearing-box-disk-v1 beyond an axisymmetric local-statistics diagnostic; it is not a global MRI disk simulation." >&2
      ;;
    grmhd-hot-flow-diagnostic|grmhd-temperature-flow-diagnostic)
      echo "warn: ${PRESENTATION_MODE_VALUE} is a linear audit presentation; ${SOURCE_MODEL_VALUE} remains a labeled diagnostic unless its separate promotion gates pass." >&2
      ;;
    "")
      if [[ "${DISK_PHYSICS_MODE_VALUE:-}" == "thick" ]]; then
        echo "warn: ${PRESENTATION_MODE_VALUE} does not promote --disk-mode thick: it is a puffed-thin phenomenological model, not a solved thick-disk flow." >&2
      fi
      ;;
  esac
}

set_temperature_flow_default_look() {
  if [[ "$LOOK_SET" -ne 0 ]]; then
    return 0
  fi
  if presentation_mode_is_scientific; then
    set_look_arg "linear"
  else
    set_look_arg "realistic"
  fi
}

canonical_source_model() {
  local model="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
  case "$model" in
    canonical|canonical-visible|canonical-visible-disk|canonical-visible-disk-v1|visible-disk-v1)
      printf 'canonical-visible-disk-v1'
      ;;
    slim|slim-disk|slim-disk-visible|slim-disk-visible-v1|super-eddington-disk|super-eddington-disk-v1)
      printf 'slim-disk-visible-v1'
      ;;
    volumetric|volumetric-disk|volumetric-visible-disk|volumetric-visible-disk-v1)
      printf 'volumetric-visible-disk-v1'
      ;;
    cinematic-physical|cinematic-physical-disk|cinematic-physical-disk-v1|physical-cinema-disk|production-visible-disk)
      printf 'cinematic-physical-disk-v1'
      ;;
    physics-constrained-cinematic|physics-constrained-cinematic-disk|physics-constrained-cinematic-disk-v1|plausible-cinematic-disk|plausible-cinematic-disk-v1)
      printf 'physics-constrained-cinematic-disk-v1'
      ;;
    grmhd-surrogate|grmhd-surrogate-disk|grmhd-surrogate-disk-v1|synthetic-grmhd-disk|surrogate-disk)
      printf 'grmhd-surrogate-disk-v1'
      ;;
    mri-shearing-box|mri-shearing-box-disk|mri-shearing-box-disk-v1|shearing-box-disk)
      printf 'mri-shearing-box-disk-v1'
      ;;
    thin|thin-reference|thin-disk|thin-disk-visible-reference|visible-reference)
      printf 'thin-disk-visible-reference'
      ;;
    mri-eddy|mri-eddy-thin-disk|mri-eddy-thin-disk-v1|rotating-mri-disk|rotation-video-disk)
      printf 'mri-eddy-thin-disk-v1'
      ;;
    mri-eddy-volume|mri-eddy-volume-v1|ks-volume-clouds)
      printf 'mri-eddy-volume-v1'
      ;;
    static-transfer|static-transfer-reference|static-transfer-reference-v1|static-emitter-reference|static-emitter-reference-v1|motionless-transfer)
      printf 'static-transfer-reference-v1'
      ;;
    grmhd-hot|grmhd-hot-flow|grmhd-structure-flow|grmhd-hot-flow-diagnostic|grmhd-structure-flow-diagnostic)
      printf 'grmhd-hot-flow-diagnostic'
      ;;
    grmhd-plasma|grmhd-plasma-fluctuation|grmhd-plasma-fluctuation-candidate|plasma-fluctuation-candidate)
      printf 'grmhd-plasma-fluctuation-candidate'
      ;;
    grmhd-visible-disk|grmhd-visible-disk-skin|grmhd-visible-disk-skin-candidate|visible-disk-skin-candidate|visible-plasma-disk-candidate)
      printf 'grmhd-visible-disk-skin-candidate'
      ;;
    thin-luminous-layer|thin-luminous-layer-candidate|grmhd-thin-luminous-layer|grmhd-photosphere-layer)
      printf 'thin-luminous-layer-candidate'
      ;;
    grmhd-temperature|grmhd-temperature-flow|grmhd-temperature-flow-diagnostic|grmhd-visible-temperature-diagnostic)
      printf 'grmhd-temperature-flow-diagnostic'
      ;;
    *)
      printf '%s' "$model"
      ;;
  esac
}

source_model_to_science_regime() {
  case "$1" in
    canonical-visible-disk-v1)
      printf 'canonical-visible-disk-v1'
      ;;
    slim-disk-visible-v1)
      printf 'slim-disk-visible-v1'
      ;;
    volumetric-visible-disk-v1)
      printf 'volumetric-visible-disk-v1'
      ;;
    cinematic-physical-disk-v1)
      printf 'cinematic-physical-disk-v1'
      ;;
    physics-constrained-cinematic-disk-v1)
      printf 'physics-constrained-cinematic-disk-v1'
      ;;
    grmhd-surrogate-disk-v1)
      printf 'grmhd-surrogate-disk-v1'
      ;;
    mri-shearing-box-disk-v1)
      printf 'mri-shearing-box-disk-v1'
      ;;
    thin-disk-visible-reference)
      printf 'thin-disk-visible-reference'
      ;;
    mri-eddy-thin-disk-v1)
      printf 'mri-eddy-thin-disk-v1'
      ;;
    mri-eddy-volume-v1)
      printf 'mri-eddy-volume-v1'
      ;;
    static-transfer-reference-v1)
      printf 'static-transfer-reference-v1'
      ;;
    grmhd-hot-flow-diagnostic)
      printf 'grmhd-hot-flow'
      ;;
    grmhd-plasma-fluctuation-candidate)
      printf 'grmhd-hot-flow'
      ;;
    grmhd-visible-disk-skin-candidate)
      printf 'grmhd-temperature-flow-scientific'
      ;;
    thin-luminous-layer-candidate)
      printf 'thin-luminous-layer-candidate'
      ;;
    grmhd-temperature-flow-diagnostic)
      printf 'grmhd-temperature-flow'
      ;;
    *)
      printf '%s' "$1"
      ;;
  esac
}

apply_source_model_defaults() {
  [[ "$SOURCE_MODEL_SET" -eq 1 ]] || return 0
  _PRE_CANONICAL_SOURCE_MODEL="$SOURCE_MODEL_VALUE"
  SOURCE_MODEL_VALUE="$(canonical_source_model "$SOURCE_MODEL_VALUE")"
  case "$SOURCE_MODEL_VALUE" in
    canonical-visible-disk-v1|slim-disk-visible-v1|volumetric-visible-disk-v1|cinematic-physical-disk-v1|physics-constrained-cinematic-disk-v1|grmhd-surrogate-disk-v1|mri-shearing-box-disk-v1|thin-disk-visible-reference|mri-eddy-thin-disk-v1|mri-eddy-volume-v1|static-transfer-reference-v1|grmhd-hot-flow-diagnostic|grmhd-plasma-fluctuation-candidate|grmhd-visible-disk-skin-candidate|thin-luminous-layer-candidate|grmhd-temperature-flow-diagnostic)
      ;;
    *)
      echo "error: --source-model must be one of canonical-visible-disk-v1, slim-disk-visible-v1, volumetric-visible-disk-v1, cinematic-physical-disk-v1, physics-constrained-cinematic-disk-v1, grmhd-surrogate-disk-v1, mri-shearing-box-disk-v1, thin-disk-visible-reference, mri-eddy-thin-disk-v1, mri-eddy-volume-v1, static-transfer-reference-v1, grmhd-hot-flow-diagnostic, grmhd-plasma-fluctuation-candidate, grmhd-visible-disk-skin-candidate, thin-luminous-layer-candidate, grmhd-temperature-flow-diagnostic" >&2
      echo "       use --science-regime ... --experimental for legacy/debug source families" >&2
      exit 2
      ;;
  esac
  if [[ "$SCIENCE_REGIME_SET" -eq 1 ]]; then
    local mapped
    mapped="$(source_model_to_science_regime "$SOURCE_MODEL_VALUE")"
    if [[ "$SCIENCE_REGIME_VALUE" != "$mapped" && "$SCIENCE_REGIME_VALUE" != "$SOURCE_MODEL_VALUE" ]]; then
      echo "error: use either --source-model or --science-regime, not both with different models" >&2
      exit 2
    fi
  fi
  SCIENCE_REGIME_VALUE="$(source_model_to_science_regime "$SOURCE_MODEL_VALUE")"
  SCIENCE_REGIME_SET=1

  if [[ "$SOURCE_QUALITY_SET" -eq 1 ]]; then
    case "$SOURCE_QUALITY_VALUE" in
      preview|standard)
        ;;
      hq|high|final)
        if [[ "$SSAA_EXPLICIT" -eq 0 ]]; then
          SSAA=2
        fi
        ;;
      *)
        echo "error: --quality must be one of preview, hq" >&2
        exit 2
        ;;
    esac
  fi
}

require_experimental_for_hidden_source() {
  [[ "$SCIENCE_REGIME_SET" -eq 1 ]] || return 0
  case "$SCIENCE_REGIME_VALUE" in
    canonical-visible-disk-v1|slim-disk-visible-v1|volumetric-visible-disk-v1|cinematic-physical-disk-v1|physics-constrained-cinematic-disk-v1|grmhd-surrogate-disk-v1|mri-shearing-box-disk-v1|thin-disk-visible-reference|mri-eddy-thin-disk-v1|mri-eddy-volume-v1|static-transfer-reference-v1|thin-visible-reference|visible-disk-reference|disk-visible-reference|thin-disk-visible-reference-hq|thin-visible-reference-hq|visible-disk-reference-hq|disk-visible-reference-hq|grmhd-hot-flow|grmhd-structure-flow|thin-luminous-layer-candidate|grmhd-thin-luminous-layer|grmhd-photosphere-layer|grmhd-temperature-flow|grmhd-temperature-flow-scientific|grmhd-temperature-flow-human-visible|grmhd-temperature-flow-hq|legacy-bh-finish-grmhd|bh-finish-grmhd|legacy-grmhd-bh-finish|legacy-thin-disk-preset-default|thin-disk-preset-default|legacy-dngr-thin-preset)
      return 0
      ;;
    *)
      if [[ "$EXPERIMENTAL_SOURCE_MODE" -eq 0 && -z "$DEBUG_SOURCE_MODE_VALUE" ]]; then
        echo "error: --science-regime $SCIENCE_REGIME_VALUE is legacy/experimental and no longer part of the recommended public source-model registry." >&2
        echo "       use --source-model canonical-visible-disk-v1, or add --experimental if you intentionally need this old path." >&2
        exit 2
      fi
      ;;
  esac
}

apply_science_regime_defaults() {
  [[ "$SCIENCE_REGIME_SET" -eq 1 ]] || return 0

  case "$SCIENCE_REGIME_VALUE" in
    canonical-visible-disk-v1|canonical-visible-disk|canonical-visible|canonical)
      set_default_disk_mode "thin"
      set_default_presentation_mode "scientific"
      if [[ "$SOURCE_QUALITY_VALUE" == "hq" || "$SOURCE_QUALITY_VALUE" == "high" || "$SOURCE_QUALITY_VALUE" == "final" ]]; then
        if [[ "$SSAA_EXPLICIT" -eq 0 ]]; then
          SSAA=2
        fi
      fi
      append_swift_default --realism-profile "canonical-visible-disk-v1"
      append_swift_default --disk-model "flow"
      append_swift_default --disk-turbulence "2.0"
      append_swift_default --disk-precision-texture "0.0"
      append_swift_default --disk-cloud-coverage "0.0"
      append_swift_default --disk-cloud-optical-depth "0.0"
      append_swift_default --teff-model "grmhd-hybrid"
      append_swift_default --teff-T0 "18000"
      append_swift_default --teff-r0 "4.8"
      append_swift_default --teff-p "0.72"
      append_swift_default --fcol "1.25"
      append_swift_default --background "off"
      if [[ "$LOOK_SET" -eq 0 ]]; then
        set_look_arg "linear"
      fi
      ;;
    volumetric-visible-disk-v1|volumetric-visible-disk|volumetric-disk)
      # Analytic LTE-gray participating-medium surrogate. Density,
      # temperature, cloud structure, and variability are prescribed; this is
      # not evolved MRI, hydrostatic vertical structure, exact transfer, or
      # slow-light source evolution. The in-model photosphere may emerge near
      # tau~1 under the selected finite-step optical-depth prescription.
      set_default_disk_mode "precision"
      set_default_presentation_mode "scientific"
      if [[ "$SOURCE_QUALITY_VALUE" == "hq" || "$SOURCE_QUALITY_VALUE" == "high" || "$SOURCE_QUALITY_VALUE" == "final" ]]; then
        if [[ "$SSAA_EXPLICIT" -eq 0 ]]; then
          SSAA=2
        fi
      fi
      append_swift_default --disk-spectral-volume "on"
      append_swift_default --disk-turbulence "0.9"
      append_swift_default --disk-precision-texture "0.0"
      append_swift_default --disk-precision-clouds "0"
      append_swift_default --disk-cloud-coverage "0.45"
      append_swift_default --disk-cloud-porosity "0.0"
      append_swift_default --disk-cloud-shadow-strength "0.0"
      append_swift_default --disk-returning-rad "0.0"
      append_swift_default --disk-scattering-albedo "0.0"
      append_swift_default --cloud-tau "4.0"
      append_swift_default --disk-volume-tau-scale "30.0"
      append_swift_default --diskH "0.22"
      append_swift_default --mdot-edd "0.18"
      append_swift_default --eta "0.1"
      append_swift_default --fcol "1.7"
      append_swift_default --background "off"
      if [[ "$LOOK_SET" -eq 0 ]]; then
        set_look_arg "linear"
      fi
      ;;
    slim-disk-visible-v1|slim-disk-visible|slim-disk|super-eddington-disk-v1)
      # Parametric slim-inspired visible surrogate. It prescribes a flattened
      # temperature profile, finite thickness, and color factor; it does not
      # solve an mdot-coupled trapping radius, radial inflow, vertical
      # structure, optical depth, or advective energy equation.
      set_default_disk_mode "thin"
      set_default_presentation_mode "scientific"
      if [[ "$SOURCE_QUALITY_VALUE" == "hq" || "$SOURCE_QUALITY_VALUE" == "high" || "$SOURCE_QUALITY_VALUE" == "final" ]]; then
        if [[ "$SSAA_EXPLICIT" -eq 0 ]]; then
          SSAA=2
        fi
      fi
      append_swift_default --realism-profile "canonical-visible-disk-v1"
      append_swift_default --disk-model "flow"
      append_swift_default --disk-turbulence "2.2"
      append_swift_default --disk-precision-texture "0.0"
      append_swift_default --disk-cloud-coverage "0.0"
      append_swift_default --disk-cloud-optical-depth "0.0"
      append_swift_default --teff-model "slim"
      append_swift_default --teff-T0 "2400000"
      append_swift_default --teff-r0 "4.0"
      append_swift_default --fcol "2.0"
      append_swift_default --diskH "0.30"
      append_swift_default --background "off"
      if [[ "$LOOK_SET" -eq 0 ]]; then
        set_look_arg "linear"
      fi
      ;;
    cinematic-physical-disk-v1|cinematic-physical-disk|physical-cinematic-disk|production-visible-disk)
      set_default_disk_mode "thin"
      set_default_presentation_mode "cinema"
      if [[ "$SOURCE_QUALITY_VALUE" == "hq" || "$SOURCE_QUALITY_VALUE" == "high" || "$SOURCE_QUALITY_VALUE" == "final" ]]; then
        if [[ "$SSAA_EXPLICIT" -eq 0 ]]; then
          SSAA=2
        fi
      fi
      append_swift_default --realism-profile "physics-constrained-cinematic-disk-v1"
      append_swift_default --disk-model "flow"
      # Physically constrained procedural source: thin/intermediate disk body
      # plus disk-coordinate stochastic heating skin. These defaults increase
      # visible source structure without enabling legacy material noise.
      append_swift_default --disk-turbulence "2.35"
      append_swift_default --disk-turbulence-inner "2.40"
      append_swift_default --disk-turbulence-outer "1.70"
      append_swift_default --disk-orbital-boost "1.08"
      append_swift_default --disk-precision-texture "0.0"
      append_swift_default --disk-cloud-coverage "0.0"
      append_swift_default --disk-cloud-optical-depth "0.0"
      append_swift_default --teff-model "grmhd-hybrid"
      append_swift_default --teff-T0 "18500"
      append_swift_default --teff-r0 "4.8"
      append_swift_default --teff-p "0.68"
      append_swift_default --fcol "1.18"
      append_swift_default --background "off"
      if [[ "$LOOK_SET" -eq 0 ]]; then
        set_look_arg "sensor-filmic"
      fi
      ;;
    physics-constrained-cinematic-disk-v1|physics-constrained-cinematic-disk|plausible-cinematic-disk|plausible-cinematic-disk-v1)
      set_default_disk_mode "thin"
      set_default_presentation_mode "scientific"
      if [[ "$SOURCE_QUALITY_VALUE" == "hq" || "$SOURCE_QUALITY_VALUE" == "high" || "$SOURCE_QUALITY_VALUE" == "final" ]]; then
        if [[ "$SSAA_EXPLICIT" -eq 0 ]]; then
          SSAA=2
        fi
      fi
      append_swift_default --realism-profile "physics-constrained-cinematic-disk-v1"
      append_swift_default --disk-model "flow"
      # Production source model: density/temperature/emissivity structure is
      # represented by disk-coordinate, Kepler-sheared source fields. Legacy
      # Perlin/noise texture is intentionally disabled.
      append_swift_default --disk-turbulence "2.30"
      append_swift_default --disk-turbulence-inner "2.40"
      append_swift_default --disk-turbulence-outer "1.55"
      append_swift_default --disk-orbital-boost "1.12"
      append_swift_default --disk-radial-drift "0.030"
      append_swift_default --pcd-density-exp "1.15"
      append_swift_default --pcd-emissivity-scale "1.22"
      append_swift_default --pcd-opacity-scale "1.0"
      append_swift_default --pcd-seed "1729"
      append_swift_default --pcd-structure-scale "1.45"
      append_swift_default --pcd-spiral-amp "0.42"
      append_swift_default --pcd-spiral-pitch "5.0"
      append_swift_default --pcd-clump-contrast "0.52"
      append_swift_default --pcd-hot-crescent "0.55"
      append_swift_default --disk-precision-texture "0.0"
      append_swift_default --disk-cloud-coverage "0.0"
      append_swift_default --disk-cloud-optical-depth "0.0"
      append_swift_default --disk-plunge-floor "0.06"
      append_swift_default --thick-scale "1.12"
      append_swift_default --teff-model "grmhd-hybrid"
      append_swift_default --teff-T0 "17800"
      append_swift_default --teff-r0 "4.8"
      append_swift_default --teff-p "0.66"
      append_swift_default --fcol "1.20"
      append_swift_default --background "off"
      if [[ "$LOOK_SET" -eq 0 ]]; then
        set_look_arg "linear"
      fi
      ;;
    grmhd-surrogate-disk-v1|synthetic-grmhd-disk|surrogate-disk)
      set_default_disk_mode "thin"
      set_default_presentation_mode "scientific"
      if [[ "$SOURCE_QUALITY_VALUE" == "hq" || "$SOURCE_QUALITY_VALUE" == "high" || "$SOURCE_QUALITY_VALUE" == "final" ]]; then
        if [[ "$SSAA_EXPLICIT" -eq 0 ]]; then
          SSAA=2
        fi
      fi
      append_swift_default --realism-profile "canonical-visible-disk-v1"
      append_swift_default --disk-model "flow"
      # Synthetic GRMHD-like surrogate, not real GRMHD data: log-radius,
      # Kepler-sheared stochastic heating and hotter skin/corona support are
      # supplied by the canonical source model's disk-coordinate field.
      append_swift_default --disk-turbulence "2.40"
      append_swift_default --disk-turbulence-inner "2.40"
      append_swift_default --disk-turbulence-outer "1.35"
      append_swift_default --disk-orbital-boost "1.12"
      append_swift_default --disk-radial-drift "0.035"
      append_swift_default --disk-precision-texture "0.0"
      append_swift_default --disk-cloud-coverage "0.0"
      append_swift_default --disk-cloud-optical-depth "0.0"
      append_swift_default --teff-model "grmhd-hybrid"
      append_swift_default --teff-T0 "16500"
      append_swift_default --teff-r0 "4.8"
      append_swift_default --teff-p "0.72"
      append_swift_default --fcol "1.22"
      append_swift_default --background "off"
      if [[ "$LOOK_SET" -eq 0 ]]; then
        set_look_arg "linear"
      fi
      ;;
    mri-shearing-box-disk-v1|mri-shearing-box-disk|mri-shearing-box)
      # Data-backed, axisymmetric local MRI moments over the existing analytic
      # thin-disk temperature/transfer backbone. A local box supplies no
      # disk-wide phase: no tile, spiral, Fourier mode, or shear winding is
      # mapped. The bridge never synthesizes a missing snapshot;
      # --disk-hdf5 or an explicit schema-v3 atlas is required.
      set_default_disk_mode "thin"
      set_default_presentation_mode "scientific"
      if [[ "$SOURCE_QUALITY_VALUE" == "hq" || "$SOURCE_QUALITY_VALUE" == "high" || "$SOURCE_QUALITY_VALUE" == "final" ]]; then
        if [[ "$SSAA_EXPLICIT" -eq 0 ]]; then
          SSAA=2
        fi
      fi
      # MRI must be data-only: canonical-visible-disk-v1 adds its own
      # procedural spectral heating field on top of the atlas.
      append_swift_default --realism-profile "mri-shearing-box-data-v1"
      append_swift_default --disk-model "atlas"
      append_swift_default --disk-atlas-density-blend "1.0"
      append_swift_default --disk-atlas-temp-scale "1.0"
      append_swift_default --disk-atlas-vr-scale "0.0"
      append_swift_default --disk-atlas-vphi-scale "1.0"
      append_swift_default --disk-turbulence "0.0"
      append_swift_default --disk-precision-texture "0.0"
      append_swift_default --disk-cloud-coverage "0.0"
      append_swift_default --disk-cloud-optical-depth "0.0"
      append_swift_default --teff-model "grmhd-hybrid"
      append_swift_default --teff-T0 "18000"
      append_swift_default --teff-r0 "4.8"
      append_swift_default --teff-p "0.72"
      # T_eff < 3e4 K on >= 99 % of hits at these defaults: colour correction
      # ~1 (docs/realism/mri_profile7_color_factor_v1.md).
      append_swift_default --fcol "1.0"
      append_swift_default --background "off"
      if [[ "$LOOK_SET" -eq 0 ]]; then
        set_look_arg "linear"
      fi
      ;;
    thin-visible|visible-thin|thin-science|scientific-thin)
      set_default_disk_mode "thin"
      set_default_presentation_mode "scientific"
      append_swift_default --realism-profile "physical"
      append_swift_default --disk-model "flow"
      if [[ "$LOOK_SET" -eq 0 ]]; then
        set_look_arg "linear"
      fi
      ;;
    thin-disk-visible-reference|thin-visible-reference|visible-disk-reference|disk-visible-reference|thin-disk-visible-reference-hq|thin-visible-reference-hq|visible-disk-reference-hq|disk-visible-reference-hq)
      set_default_disk_mode "thin"
      set_default_presentation_mode "scientific"
      if [[ "$SCIENCE_REGIME_VALUE" == *-hq && "$SSAA_EXPLICIT" -eq 0 ]]; then
        SSAA=2
      fi
      append_swift_default --realism-profile "physical"
      append_swift_default --disk-model "flow"
      append_swift_default --disk-turbulence "0.0"
      append_swift_default --disk-precision-texture "0.0"
      append_swift_default --disk-cloud-coverage "0.0"
      append_swift_default --disk-cloud-optical-depth "0.0"
      # The thin reference always uses the physical Page--Thorne/NT effective
      # temperature derived from --bh-mass, --disk-mdot-edd and
      # --disk-radiative-efficiency (thin_teff in disk_models.metal).  The
      # former non-paper-grade branch normalised the NT shape to a hand-set
      # T0=11500 K with fcol=1.35, which made the disk colour a free look
      # parameter instead of a physical output.  Parametric T0/r0/p are inert
      # for NT and are therefore not appended.
      append_swift_default --teff-model "nt"
      append_swift_default --fcol "1.0"
      append_swift_default --background "off"
      if [[ "$LOOK_SET" -eq 0 ]]; then
        set_look_arg "linear"
      fi
      ;;
    mri-eddy-thin-disk-v1|mri-eddy-thin-disk-v1-hq)
      # Rotation-video source: the NT/Page--Thorne thin reference with a
      # mean-flux-preserving log-normal MRI dissipation field (sheared,
      # finite-lifetime waves advected by Kerr Omega; see
      # docs/realism/mri_eddy_thin_disk_v1.md).  --disk-turbulence is the
      # ln-flux standard deviation sigma; --disk-time sets the epoch.
      set_default_disk_mode "thin"
      set_default_presentation_mode "scientific"
      if [[ "$SCIENCE_REGIME_VALUE" == *-hq && "$SSAA_EXPLICIT" -eq 0 ]]; then
        SSAA=2
      fi
      append_swift_default --realism-profile "mri-eddy-thin-disk-v1"
      # Visible limb law of the grey photosphere per wavelength
      # (docs/realism/thin_limb_grey_eddington_mono_v1.md).  Not for
      # certified runs: the reference benchmarks (KERRBB/Gyoto) declare the
      # bolometric 0.5 + 0.75 mu law, which stays the Swift default.
      if [[ "$SCIENCE_CERTIFICATION_VALUE" == "none" && "$PAPER_GRADE_ALIAS_COUNT" -eq 0 ]]; then
        append_swift_default --thin-limb-law "grey-eddington-mono-v1"
      fi
      append_swift_default --disk-model "flow"
      append_swift_default --disk-turbulence "0.8"
      append_swift_default --disk-precision-texture "0.0"
      append_swift_default --disk-cloud-coverage "0.0"
      append_swift_default --disk-cloud-optical-depth "0.0"
      append_swift_default --teff-model "nt"
      append_swift_default --fcol "1.0"
      append_swift_default --background "off"
      if [[ "$LOOK_SET" -eq 0 ]]; then
        set_look_arg "linear"
      fi
      ;;
    mri-eddy-volume-v1|mri-eddy-volume-v1-hq)
      # KS-VOL: the mri-eddy-thin-disk-v1 dissipation field carried by a
      # gray LTE vertical layer (|z| <= 4H, Gaussian density, Eddington
      # T(tau_z)) with porosity clumps, integrated by backward transfer on the
      # Kerr-Schild tracer (docs/realism/kerr_ks_volume_clouds_v1.md).
      # --disk-cloud-optical-depth = vertical tau0 of the smooth layer,
      # --disk-cloud-porosity = clump-free area fraction p,
      # --disk-cloud-aspect = clump aspect kappa_c (H units).
      set_default_disk_mode "thin"
      set_default_presentation_mode "scientific"
      if [[ "$SCIENCE_REGIME_VALUE" == *-hq && "$SSAA_EXPLICIT" -eq 0 ]]; then
        SSAA=2
      fi
      append_swift_default --realism-profile "mri-eddy-thin-disk-v1"
      append_swift_default --disk-volume-ks-v1 "1"
      append_swift_default --thin-limb-law "grey-eddington-mono-v1"
      append_swift_default --metric "kerr"
      append_swift_default --kerr-chart "ks"
      append_swift_default --disk-model "flow"
      append_swift_default --disk-turbulence "0.8"
      append_swift_default --disk-precision-texture "0.0"
      append_swift_default --disk-cloud-coverage "0.0"
      append_swift_default --disk-cloud-optical-depth "10.0"
      append_swift_default --disk-cloud-porosity "0.25"
      append_swift_default --disk-cloud-aspect "1.5"
      append_swift_default --teff-model "nt"
      append_swift_default --fcol "1.0"
      append_swift_default --background "off"
      if [[ "$LOOK_SET" -eq 0 ]]; then
        set_look_arg "linear"
      fi
      ;;
    static-transfer-reference-v1|static-transfer-reference|static-emitter-reference|motionless-transfer)
      set_default_disk_mode "thin"
      set_default_presentation_mode "scientific"
      append_swift_default --realism-profile "physical"
      append_swift_default --disk-model "flow"
      append_swift_default --metric "schwarzschild"
      append_swift_default --spin "0.0"
      append_swift_default --disk-orbital-boost "0.0"
      append_swift_default --disk-orbital-boost-inner "0.0"
      append_swift_default --disk-orbital-boost-outer "0.0"
      append_swift_default --disk-radial-drift "0.0"
      append_swift_default --disk-radial-drift-inner "0.0"
      append_swift_default --disk-radial-drift-outer "0.0"
      append_swift_default --disk-turbulence "0.0"
      append_swift_default --disk-turbulence-inner "0.0"
      append_swift_default --disk-turbulence-outer "0.0"
      append_swift_default --disk-precision-texture "0.0"
      append_swift_default --disk-cloud-coverage "0.0"
      append_swift_default --disk-cloud-optical-depth "0.0"
      append_swift_default --teff-model "grmhd-hybrid"
      append_swift_default --teff-T0 "11500"
      append_swift_default --teff-r0 "4.8"
      append_swift_default --teff-p "0.72"
      append_swift_default --fcol "1.35"
      append_swift_default --background "off"
      if [[ "$LOOK_SET" -eq 0 ]]; then
        set_look_arg "linear"
      fi
      ;;
    plausible-disk-v1|plausible-disk|thin-plausible-disk|plausible-disk-v1-hq|plausible-disk-hq|thin-plausible-disk-hq)
      set_default_disk_mode "thin"
      set_default_presentation_mode "scientific"
      if [[ "$SCIENCE_REGIME_VALUE" == *-hq && "$SSAA_EXPLICIT" -eq 0 ]]; then
        SSAA=2
      fi
      append_swift_default --realism-profile "plausible-disk-v1"
      append_swift_default --disk-model "flow"
      append_swift_default --disk-turbulence "1.6"
      append_swift_default --disk-precision-texture "0.0"
      append_swift_default --disk-cloud-coverage "0.0"
      append_swift_default --disk-cloud-optical-depth "0.0"
      append_swift_default --teff-model "grmhd-hybrid"
      append_swift_default --teff-T0 "15000"
      append_swift_default --teff-r0 "4.8"
      append_swift_default --teff-p "0.72"
      append_swift_default --fcol "1.25"
      append_swift_default --background "off"
      if [[ "$LOOK_SET" -eq 0 ]]; then
        set_look_arg "linear"
      fi
      ;;
    experience|thin-experience|human|human-visible|eye-visible|eye)
      set_default_disk_mode "thin"
      set_default_presentation_mode "eye"
      append_swift_default --realism-profile "physical"
      append_swift_default --disk-model "flow"
      if [[ "$LOOK_SET" -eq 0 ]]; then
        set_look_arg "realistic"
      fi
      ;;
    dngr-thin|interstellar-thin|interstellar-physics|gargantua-thin)
      set_default_disk_mode "thin"
      set_default_presentation_mode "eye"
      append_swift_default --realism-profile "physical"
      append_swift_default --disk-model "flow"
      if [[ "$LOOK_SET" -eq 0 ]]; then
        set_look_arg "realistic"
      fi
      ;;
    dngr-flow|interstellar-flow|experience-flow|thin-photosphere-flow|photosphere-flow)
      set_default_disk_mode "thin"
      set_default_presentation_mode "eye"
      append_swift_default --realism-profile "physical-flow"
      append_swift_default --disk-model "flow"
      append_swift_default --disk-turbulence "0.30"
      if [[ "$LOOK_SET" -eq 0 ]]; then
        set_look_arg "realistic"
      fi
      ;;
    dngr-volume|interstellar-volume|thin-volume|photosphere-volume|volumetric-thin|legacy-thin-disk-preset-default|thin-disk-preset-default|legacy-dngr-thin-preset)
      set_default_disk_mode "precision"
      set_default_presentation_mode "eye"
      LEGACY_THIN_DISK_PRESET_DEFAULT=0
      case "$SCIENCE_REGIME_VALUE" in
        legacy-thin-disk-preset-default|thin-disk-preset-default|legacy-dngr-thin-preset)
          LEGACY_THIN_DISK_PRESET_DEFAULT=1
          if [[ "$METRIC_EXPLICIT" -eq 0 ]]; then
            METRIC_VALUE="kerr"
            SWIFT_ARGS+=(--metric "kerr")
          fi
          if ! swift_arg_present --preset; then
            PRESET_VALUE="thin-disk"
            SWIFT_ARGS+=(--preset "thin-disk")
          fi
          append_swift_default --spin "0.92"
          ;;
      esac
      PIPELINE_MODE="gpu-only"
      if [[ "$DISK_REPR_SET" -eq 0 ]]; then
        DISK_REPR_SET=1
        DISK_REPR_VALUE="3d"
      fi
      DISK_VOLUME_REQUESTED=1
      [[ -z "$DISK_VOLUME_TAU_SCALE" ]] && DISK_VOLUME_TAU_SCALE="0.0015"
      [[ -z "$DISK_VOLUME_Z_MAX" ]] && DISK_VOLUME_Z_MAX="0.16"
      append_swift_default --realism-profile "physical-flow"
      append_swift_default --disk-model "flow"
      append_swift_default --teff-model "parametric"
      append_swift_default --teff-T0 "5000"
      append_swift_default --teff-r0 "5.0"
      append_swift_default --teff-p "0.75"
      # The finite 3D photosphere reads as a narrow line from the old
      # near-midplane realistic camera. Lift the default observer slightly above
      # the disk so the visible gas volume and lensed secondary images are
      # present without changing the physical transport. Keep named non-realistic
      # camera presets intact unless the user explicitly overrides --camZ.
      case "${PRESET_VALUE:-realistic}" in
        realistic|natural|observational)
          append_swift_default --camZ "3.5"
          ;;
      esac
      append_swift_default --exposure-mode "fixed"
      append_swift_default --exposure-ev "-17"
      append_swift_default --background "off"
      append_swift_default --disk-precision-texture "0.20"
      append_swift_default --disk-cloud-coverage "0.35"
      append_swift_default --disk-cloud-porosity "0.12"
      append_swift_default --cloud-tau "0.55"
      if [[ "$LOOK_SET" -eq 0 ]]; then
        set_look_arg "realistic"
      fi
      ;;
    grmhd-temperature-flow|grmhd-visible-flow|grmhd-thermal-flow|temperature-flow|grmhd-temperature-flow-hq|grmhd-visible-flow-hq|grmhd-thermal-flow-hq|temperature-flow-hq|grmhd-temperature-flow-scientific|grmhd-temperature-science|grmhd-visible-flow-scientific|grmhd-visible-science|grmhd-temperature-flow-eye|grmhd-temperature-eye|grmhd-temperature-flow-human-visible|grmhd-human-visible-flow|legacy-bh-finish-grmhd|bh-finish-grmhd|legacy-grmhd-bh-finish)
      set_default_disk_mode "grmhd"
      GRMHD_TEMPERATURE_T0_DEFAULT="6500"
      GRMHD_TEMPERATURE_P_DEFAULT="0.75"
      GRMHD_VISIBLE_DISK_SKIN_CANDIDATE=0
      LEGACY_BH_FINISH_GRMHD=0
      case "$SCIENCE_REGIME_VALUE" in
        legacy-bh-finish-grmhd|bh-finish-grmhd|legacy-grmhd-bh-finish)
          LEGACY_BH_FINISH_GRMHD=1
          set_default_presentation_mode "eye"
          GRMHD_TEMPERATURE_T0_DEFAULT="6500"
          ;;
        *scientific*|*science)
          set_default_presentation_mode "scientific"
          GRMHD_TEMPERATURE_T0_DEFAULT="6500"
          ;;
        *human-visible*|*eye*)
          set_default_presentation_mode "eye"
          GRMHD_TEMPERATURE_T0_DEFAULT="5000"
          ;;
        *)
          set_default_presentation_mode "eye"
          GRMHD_TEMPERATURE_T0_DEFAULT="6500"
          ;;
      esac
      if [[ "${SOURCE_MODEL_VALUE:-}" == "grmhd-visible-disk-skin-candidate" ||
            ( "${SOURCE_MODEL_VALUE:-}" == "grmhd-temperature-flow-scientific" &&
              "${_PRE_CANONICAL_SOURCE_MODEL:-}" == "grmhd-visible-disk-skin-candidate" ) ]]; then
        GRMHD_VISIBLE_DISK_SKIN_CANDIDATE=1
        # Keep the film-visible candidate in an optical photosphere regime:
        # several-thousand-K gas still contributes visible red/near-red photons,
        # so avoid making the outer disk disappear through an overly cool,
        # steep reference body profile.
        GRMHD_TEMPERATURE_T0_DEFAULT="8600"
        GRMHD_TEMPERATURE_P_DEFAULT="0.58"
      fi
      PIPELINE_MODE="gpu-only"
      if [[ "$SCIENCE_REGIME_VALUE" == *-hq && "$SSAA_EXPLICIT" -eq 0 ]]; then
        SSAA=2
      fi
      if [[ "$LEGACY_BH_FINISH_GRMHD" -eq 1 ]]; then
        if [[ "$METRIC_EXPLICIT" -eq 0 ]]; then
          METRIC_VALUE="kerr"
          SWIFT_ARGS+=(--metric "kerr")
        fi
        if [[ -z "$DISK_HDF5_PATH" ]]; then
          # Prefer the persistent in-repo copy (survives reboots); fall back to the
          # historical volatile /tmp locations for older setups.
          LEGACY_BH_FINISH_GRMHD_SNAPSHOT="$ROOT_DIR/data/grmhd/SANE_a0_torus.out0.05010.h5"
          if [[ -f "$LEGACY_BH_FINISH_GRMHD_SNAPSHOT" ]]; then
            DISK_HDF5_PATH="$LEGACY_BH_FINISH_GRMHD_SNAPSHOT"
          elif [[ -f "/tmp/bh_real_grmhd_sequence/SANE_a0_torus.out0.05010.h5" ]]; then
            DISK_HDF5_PATH="/tmp/bh_real_grmhd_sequence/SANE_a0_torus.out0.05010.h5"
          elif [[ -f "/private/tmp/bh_real_grmhd_sequence/SANE_a0_torus.out0.05010.h5" ]]; then
            DISK_HDF5_PATH="/private/tmp/bh_real_grmhd_sequence/SANE_a0_torus.out0.05010.h5"
          else
            echo "error: legacy-bh-finish-grmhd requires the Illinois SANE a0 dump 05010 HDF5 snapshot." >&2
            echo "       expected: $LEGACY_BH_FINISH_GRMHD_SNAPSHOT" >&2
            echo "       fetch with: Blackhole/scripts/fetch_illinois_grmhd_snapshot.py --flux SANE --spin 0 --dump 05010 --out-dir \"$ROOT_DIR/data/grmhd\"" >&2
            exit 2
          fi
        fi
        if ! swift_arg_present --preset; then
          PRESET_VALUE="realistic"
          SWIFT_ARGS+=(--preset "realistic")
        fi
        append_swift_default --spin "0.92"
        append_swift_default --grmhd-smooth-weight "state"
      fi
      set_temperature_flow_default_look
      append_swift_default --visible-mode "on"
      append_swift_default --visible-policy "physical"
      append_swift_default --visible-emission-model "blackbody"
      append_swift_default --teff-model "grmhd-hybrid"
      # Default this regime to a validation/viewing camera that sees the whole
      # lensed flow. The generic "realistic" preset is a close fly-by camera and
      # makes the finite GRMHD volume look like a cropped partial sheet.
      append_swift_default --camX "0"
      append_swift_default --camY "-18"
      append_swift_default --camZ "5.5"
      append_swift_default --fov "58"
      append_swift_default --thermal-transfer-mode "volume"
      append_swift_default --thin-photosphere "off"
      append_swift_default --corona-layer "off"
      append_swift_default --disk-cool-absorption "off"
      append_swift_default --visible-kappa "0.0015"
      append_swift_default --disk-precision-texture "0.70"
      append_swift_default --teff-T0 "$GRMHD_TEMPERATURE_T0_DEFAULT"
      append_swift_default --teff-p "$GRMHD_TEMPERATURE_P_DEFAULT"
      if [[ "$LEGACY_BH_FINISH_GRMHD" -eq 1 ]]; then
        case "$(printf '%s' "$PRESENTATION_MODE_VALUE" | tr '[:upper:]' '[:lower:]')" in
          cinema)
            append_swift_default --camera-model "cinematic"
            append_swift_default --realism-profile "cinematic"
            ;;
          scientific|science|master)
            append_swift_default --exposure-mode "fixed"
            append_swift_default --exposure-ev "0"
            ;;
          *)
            append_swift_default --camera-model "eye"
            append_swift_default --realism-profile "physical"
            ;;
        esac
      fi
      if [[ "$GRMHD_VISIBLE_DISK_SKIN_CANDIDATE" -eq 1 ]]; then
        append_swift_default --disk-grmhd-emission-scale "1.25e-10"
      else
        append_swift_default --disk-grmhd-emission-scale "1e-10"
      fi
      if [[ "$GRMHD_VISIBLE_DISK_SKIN_CANDIDATE" -eq 1 ]]; then
        append_swift_default --grmhd-smooth-weight "visible-reference-skin"
        append_swift_default --grmhd-smooth-emission-scale "1.75"
        append_swift_default --grmhd-cloud-emission-scale "2.10"
      fi
      ;;
    grmhd-hot-flow|hot-flow|grmhd-flow|grmhd-synchrotron|flow-science|grmhd-structure-flow|structure-flow|grmhd-9band-flow|grmhd-dynamic-flow)
      set_default_disk_mode "grmhd"
      set_default_presentation_mode "scientific"
      PIPELINE_MODE="gpu-only"
      if [[ "$LOOK_SET" -eq 0 ]]; then
        set_look_arg "structure"
      fi
      append_swift_default --visible-mode "on"
      append_swift_default --visible-policy "physical"
      append_swift_default --visible-emission-model "synchrotron"
      append_swift_default --visible-synch-alpha "0.7"
      append_swift_default --visible-synch-scale "1.0"
      append_swift_default --teff-model "grmhd-hybrid"
      append_swift_default --thin-photosphere "off"
      append_swift_default --corona-layer "on"
      append_swift_default --corona-h-over-r "0.18"
      append_swift_default --thermal-transfer-mode "volume"
      append_swift_default --disk-cool-absorption "off"
      ;;
    thin-luminous-layer-candidate|grmhd-thin-luminous-layer|grmhd-photosphere-layer)
      set_default_disk_mode "grmhd"
      set_default_presentation_mode "scientific"
      PIPELINE_MODE="gpu-only"
      append_swift_default --visible-mode "on"
      append_swift_default --visible-policy "physical"
      append_swift_default --visible-emission-model "blackbody"
      append_swift_default --teff-model "grmhd-hybrid"
      append_swift_default --thermal-transfer-mode "volume"
      append_swift_default --thin-photosphere "on"
      append_swift_default --thin-h-over-r-base "0.018"
      append_swift_default --thin-h-over-r-inner "0.012"
      append_swift_default --thin-h-over-r-outer "0.028"
      append_swift_default --thin-weight-power-emission "2.0"
      append_swift_default --thin-weight-power-absorption "3.0"
      append_swift_default --corona-layer "off"
      append_swift_default --disk-cool-absorption "off"
      append_swift_default --visible-kappa "0.02"
      ;;
    grmhd-eye-flow|hot-flow-eye|grmhd-human-flow|human-grmhd-flow)
      set_default_disk_mode "grmhd"
      set_default_presentation_mode "eye"
      PIPELINE_MODE="gpu-only"
      if [[ "$LOOK_SET" -eq 0 ]]; then
        set_look_arg "structure"
      fi
      append_swift_default --visible-mode "on"
      append_swift_default --visible-policy "physical"
      append_swift_default --visible-emission-model "synchrotron"
      append_swift_default --visible-synch-alpha "0.7"
      append_swift_default --visible-synch-scale "1.0"
      append_swift_default --teff-model "grmhd-hybrid"
      append_swift_default --thin-photosphere "off"
      append_swift_default --corona-layer "on"
      append_swift_default --corona-h-over-r "0.18"
      append_swift_default --thermal-transfer-mode "volume"
      append_swift_default --disk-cool-absorption "off"
      ;;
    grmhd-photosphere-atlas|grmhd-atlas|grmhd-thin-photosphere|grmhd-thin-eye)
      set_default_disk_mode "thin"
      set_default_presentation_mode "eye"
      PIPELINE_MODE="gpu-only"
      DISK_HDF5_PRESET="grmhd-photosphere"
      DISK_HDF5_ATLAS_MODE="photosphere"
      [[ -z "$DISK_HDF5_PHOTOSPHERE_CONTRAST" ]] && DISK_HDF5_PHOTOSPHERE_CONTRAST="3.2"
      [[ -z "$DISK_HDF5_PHOTOSPHERE_MAX_RATIO" ]] && DISK_HDF5_PHOTOSPHERE_MAX_RATIO="32.0"
      [[ -z "$DISK_HDF5_PHOTOSPHERE_CORONA_MIX" ]] && DISK_HDF5_PHOTOSPHERE_CORONA_MIX="0.18"
      [[ -z "$DISK_HDF5_PHOTOSPHERE_CORONA_H_OVER_R" ]] && DISK_HDF5_PHOTOSPHERE_CORONA_H_OVER_R="0.35"
      append_swift_default --disk-model "atlas"
      append_swift_default --realism-profile "observational"
      append_swift_default --disk-atlas-temp-scale "1.15"
      append_swift_default --disk-atlas-density-blend "1.0"
      if [[ "$LOOK_SET" -eq 0 ]]; then
        set_look_arg "realistic"
      fi
      ;;
    grmhd-photosphere|photosphere-diagnostic|grmhd-visible-photosphere)
      set_default_disk_mode "grmhd"
      set_default_presentation_mode "scientific"
      PIPELINE_MODE="gpu-only"
      append_swift_default --visible-mode "on"
      append_swift_default --visible-policy "physical"
      append_swift_default --visible-emission-model "blackbody"
      append_swift_default --teff-model "grmhd-hybrid"
      append_swift_default --thin-photosphere "auto"
      append_swift_default --thermal-transfer-mode "auto"
      append_swift_default --visible-kappa "0.02"
      append_swift_default --disk-cool-absorption "off"
      echo "warn: --science-regime grmhd-photosphere is a diagnostic photosphere path; use thin-visible/experience for human-visible thin disk renders." >&2
      ;;
    *)
      echo "error: --science-regime must be one of thin-visible, thin-disk-visible-reference, thin-disk-visible-reference-hq, plausible-disk-v1, plausible-disk-v1-hq, experience, dngr-thin, dngr-flow, dngr-volume, legacy-thin-disk-preset-default, grmhd-temperature-flow, grmhd-temperature-flow-scientific, grmhd-temperature-flow-human-visible, grmhd-temperature-flow-hq, legacy-bh-finish-grmhd, grmhd-hot-flow, grmhd-structure-flow, grmhd-eye-flow, grmhd-photosphere-atlas, grmhd-photosphere" >&2
      exit 2
      ;;
  esac
}

configure_grmhd_source_fidelity() {
  # Contrast and residual smoothing alter imported HDF5 primitives after the
  # coordinate/vector conversion.  Public data-backed diagnostics therefore
  # use a neutral bridge regardless of presentation mode.  The explicitly
  # phenomenological/legacy source names remain separate opt-in paths.
  case "${SOURCE_MODEL_VALUE:-}" in
    grmhd-visible-disk-skin-candidate)
      GRMHD_SOURCE_FIDELITY_POLICY="diagnostic-filtered-surrogate"
      ;;
    grmhd-plasma-fluctuation-candidate)
      GRMHD_SOURCE_FIDELITY_POLICY="diagnostic-filtered-surrogate-opt-in"
      ;;
    grmhd-hot-flow-diagnostic|grmhd-temperature-flow-diagnostic|thin-luminous-layer-candidate)
      GRMHD_SOURCE_FIDELITY_POLICY="source-faithful"
      ;;
  esac

  if [[ "$GRMHD_SOURCE_FIDELITY_POLICY" == "not-applicable" ]]; then
    case "${SCIENCE_REGIME_VALUE:-}" in
      legacy-bh-finish-grmhd|bh-finish-grmhd|legacy-grmhd-bh-finish)
        GRMHD_SOURCE_FIDELITY_POLICY="legacy-filtered"
        ;;
      grmhd-temperature-flow|grmhd-visible-flow|grmhd-thermal-flow|temperature-flow|\
      grmhd-temperature-flow-hq|grmhd-visible-flow-hq|grmhd-thermal-flow-hq|temperature-flow-hq|\
      grmhd-temperature-flow-scientific|grmhd-temperature-science|grmhd-visible-flow-scientific|\
      grmhd-visible-science|grmhd-temperature-flow-eye|grmhd-temperature-eye|\
      grmhd-temperature-flow-human-visible|grmhd-human-visible-flow|grmhd-hot-flow|hot-flow|\
      grmhd-flow|grmhd-synchrotron|flow-science|grmhd-structure-flow|structure-flow|\
      grmhd-9band-flow|grmhd-dynamic-flow|thin-luminous-layer-candidate|\
      grmhd-thin-luminous-layer|grmhd-photosphere-layer|grmhd-eye-flow|hot-flow-eye|\
      grmhd-human-flow|human-grmhd-flow|grmhd-photosphere|photosphere-diagnostic|\
      grmhd-visible-photosphere)
        GRMHD_SOURCE_FIDELITY_POLICY="source-faithful"
        ;;
    esac
  fi

  if [[ "$GRMHD_SOURCE_FIDELITY_POLICY" == "not-applicable" &&
        "${DISK_PHYSICS_MODE_VALUE:-}" == "grmhd" ]]; then
    GRMHD_SOURCE_FIDELITY_POLICY="source-faithful"
  fi

  case "$GRMHD_SOURCE_FIDELITY_POLICY" in
    diagnostic-filtered-surrogate|legacy-filtered)
      [[ -z "$DISK_GRMHD_PHI_CONTRAST" ]] && DISK_GRMHD_PHI_CONTRAST="1.8"
      [[ -z "$DISK_GRMHD_PHI_CONTRAST_MAX_RATIO" ]] && DISK_GRMHD_PHI_CONTRAST_MAX_RATIO="8.0"
      [[ -z "$DISK_GRMHD_PHI_RESIDUAL_SMOOTH" ]] && DISK_GRMHD_PHI_RESIDUAL_SMOOTH="0.45"
      [[ -z "$DISK_GRMHD_PHI_RESIDUAL_SMOOTH_PASSES" ]] && DISK_GRMHD_PHI_RESIDUAL_SMOOTH_PASSES="1"
      [[ -z "$DISK_GRMHD_RZ_RESIDUAL_SMOOTH" ]] && DISK_GRMHD_RZ_RESIDUAL_SMOOTH="0.18"
      [[ -z "$DISK_GRMHD_RZ_RESIDUAL_SMOOTH_PASSES" ]] && DISK_GRMHD_RZ_RESIDUAL_SMOOTH_PASSES="1"
      ;;
    diagnostic-filtered-surrogate-opt-in)
      [[ -z "$DISK_GRMHD_PHI_CONTRAST" ]] && DISK_GRMHD_PHI_CONTRAST="1.0"
      [[ -z "$DISK_GRMHD_PHI_CONTRAST_MAX_RATIO" ]] && DISK_GRMHD_PHI_CONTRAST_MAX_RATIO="64.0"
      [[ -z "$DISK_GRMHD_PHI_RESIDUAL_SMOOTH" ]] && DISK_GRMHD_PHI_RESIDUAL_SMOOTH="0.0"
      [[ -z "$DISK_GRMHD_PHI_RESIDUAL_SMOOTH_PASSES" ]] && DISK_GRMHD_PHI_RESIDUAL_SMOOTH_PASSES="1"
      [[ -z "$DISK_GRMHD_RZ_RESIDUAL_SMOOTH" ]] && DISK_GRMHD_RZ_RESIDUAL_SMOOTH="0.0"
      [[ -z "$DISK_GRMHD_RZ_RESIDUAL_SMOOTH_PASSES" ]] && DISK_GRMHD_RZ_RESIDUAL_SMOOTH_PASSES="1"
      ;;
    source-faithful)
      [[ -z "$DISK_GRMHD_PHI_CONTRAST" ]] && DISK_GRMHD_PHI_CONTRAST="1.0"
      [[ -z "$DISK_GRMHD_PHI_CONTRAST_MAX_RATIO" ]] && DISK_GRMHD_PHI_CONTRAST_MAX_RATIO="64.0"
      [[ -z "$DISK_GRMHD_PHI_RESIDUAL_SMOOTH" ]] && DISK_GRMHD_PHI_RESIDUAL_SMOOTH="0.0"
      [[ -z "$DISK_GRMHD_PHI_RESIDUAL_SMOOTH_PASSES" ]] && DISK_GRMHD_PHI_RESIDUAL_SMOOTH_PASSES="1"
      [[ -z "$DISK_GRMHD_RZ_RESIDUAL_SMOOTH" ]] && DISK_GRMHD_RZ_RESIDUAL_SMOOTH="0.0"
      [[ -z "$DISK_GRMHD_RZ_RESIDUAL_SMOOTH_PASSES" ]] && DISK_GRMHD_RZ_RESIDUAL_SMOOTH_PASSES="1"
      if ! awk -v c="$DISK_GRMHD_PHI_CONTRAST" \
          -v ps="$DISK_GRMHD_PHI_RESIDUAL_SMOOTH" \
          -v rs="$DISK_GRMHD_RZ_RESIDUAL_SMOOTH" \
          'BEGIN { exit !(c == 1.0 && ps == 0.0 && rs == 0.0) }'; then
        echo "error: the data-backed GRMHD diagnostic requires a source-faithful HDF5 bridge (phi contrast=1, phi/r-z residual smoothing=0)." >&2
        echo "       source-altering filters cannot be attached to ${SOURCE_MODEL_VALUE:-this GRMHD route}; use --source-model grmhd-visible-disk-skin-candidate for an explicitly phenomenological visualization." >&2
        exit 2
      fi
      ;;
  esac
}

validate_grmhd_physical_unit_request() {
  [[ "$DISK_GRMHD_PHYSICAL_UNITS" == "calibrated" ]] || return 0
  if [[ "$GRMHD_SOURCE_FIDELITY_POLICY" == "not-applicable" ]]; then
    echo "error: --disk-grmhd-units calibrated requires a GRMHD volume source." >&2
    exit 2
  fi
  local missing=()
  local target_count=0
  local direct_count=0
  [[ -n "$GRMHD_TARGET_MDOT_KG_S" ]] && target_count=$((target_count + 1))
  [[ -n "$GRMHD_TARGET_MDOT_EDD" ]] && target_count=$((target_count + 1))
  [[ -n "$DISK_GRMHD_RHO0_G_CM3" ]] && direct_count=$((direct_count + 1))
  [[ -n "$DISK_GRMHD_M_UNIT_G" ]] && direct_count=$((direct_count + 1))
  if (( target_count + direct_count != 1 )); then
    missing+=("exactly one normalization basis: --mdot, --mdot-edd, --disk-grmhd-rho0-g-cm3, or --disk-grmhd-m-unit-g")
  fi
  if (( direct_count > 0 )); then
    (( target_count == 0 )) || missing+=("no target Mdot with direct rho0/M_unit normalization")
    [[ -z "$DISK_GRMHD_MDOT_CODE" ]] || missing+=("no --disk-grmhd-mdot-code with direct normalization")
    [[ -z "$DISK_GRMHD_MDOT_CODE_PROVENANCE" ]] || missing+=("no --disk-grmhd-mdot-code-provenance with direct normalization")
    [[ -z "$GRMHD_EDDINGTON_EFFICIENCY" ]] || missing+=("no --eta with direct normalization")
  else
    [[ -n "$DISK_GRMHD_MDOT_CODE" ]] || missing+=("--disk-grmhd-mdot-code")
    [[ -n "$DISK_GRMHD_MDOT_CODE_PROVENANCE" ]] || missing+=("--disk-grmhd-mdot-code-provenance")
    [[ -n "$GRMHD_EDDINGTON_EFFICIENCY" ]] || missing+=("--eta")
  fi
  [[ "$DISK_GRMHD_COMPOSITION" == "fully-ionized-h-he" ]] || missing+=("--disk-grmhd-composition fully-ionized-h-he")
  [[ -n "$DISK_GRMHD_HYDROGEN_MASS_FRACTION" ]] || missing+=("--disk-grmhd-hydrogen-mass-fraction")
  if [[ "$DISK_GRMHD_ELECTRON_MODEL_SET" -ne 1 || "$DISK_GRMHD_ELECTRON_MODEL" != "eht-r-beta-v1" ||
        "$DISK_GRMHD_ELECTRON_R_LOW_SET" -ne 1 || "$DISK_GRMHD_ELECTRON_R_HIGH_SET" -ne 1 ||
        "$DISK_GRMHD_U_TO_THETAE_SET" -ne 0 ]]; then
    missing+=("explicit eht-r-beta-v1 model with R_low/R_high and no uToThetae")
  fi
  if ! awk -v x="$DISK_GRMHD_HYDROGEN_MASS_FRACTION" \
      'BEGIN { exit !(x != "" && x + 0.0 == 1.0) }'; then
    missing+=("--disk-grmhd-hydrogen-mass-fraction 1.0 (v1 fully ionized hydrogen)")
  fi
  if [[ "${#missing[@]}" -gt 0 ]]; then
    echo "error: calibrated GRMHD physical units require: ${missing[*]}" >&2
    exit 2
  fi
}

validate_grmhd_source_fidelity_metadata() {
  local meta_path="$1"
  "$PYTHON_BIN" - "$meta_path" <<'PY'
import json
import sys

with open(sys.argv[1], "r", encoding="utf-8") as f:
    meta = json.load(f)
fidelity = meta.get("sourceFidelity", {})
phi = meta.get("phiContrast", {})
native = meta.get("format") == "grmhd_native_harm_dual_float4_v1"
neutral = native or (
    abs(float(phi.get("factor", float("nan"))) - 1.0) < 1.0e-12
    and float(phi.get("residualSmooth", float("nan"))) == 0.0
    and float(phi.get("rzResidualSmooth", float("nan"))) == 0.0
)
native_contract = (not native) or (
    fidelity.get("sampledPrimitiveFieldRepresentationExact") is False
    and fidelity.get("runtimePrimitiveFirstOrderingProven") is True
    and fidelity.get("runtimeNumericAgreementWithinDeclaredBinary32Tolerance") is True
    and fidelity.get("runtimeMathematicalExactness") is False
    and meta.get("nativeRuntimeGridV1", {}).get("primitiveFirstClosure") is True
    and meta.get("runtimeMetalValidationV1", {}).get("actualMetalReadbackPassed") is True
)
if not (
    fidelity.get("resolvedPolicy") == "source-faithful"
    and fidelity.get("sourceFieldsFaithful") is True
    and fidelity.get("postprocessModified") is False
    and neutral
    and native_contract
):
    raise SystemExit(
        "error: GRMHD metadata does not satisfy the source-faithful preprocessing contract"
    )
PY
}

validate_grmhd_physical_units_metadata() {
  local meta_path="$1"
  "$PYTHON_BIN" - "$meta_path" <<'PY'
import json
import sys

with open(sys.argv[1], "r", encoding="utf-8") as f:
    meta = json.load(f)
units = meta.get("physicalUnitsV1", {})
provenance = meta.get("volumeProvenanceV1", {})
inputs = units.get("inputs", {})
derived = units.get("derived", {})
target_kind = inputs.get("targetKind")
direct = target_kind in {"direct-density-scale", "direct-mass-unit"}
direct_contract = True
if direct:
    direct_contract = (
        units.get("absoluteMdotClaimAllowed") is False
        and units.get("scientificPromotionAllowed") is False
        and inputs.get("normalizationBasis") == target_kind
        and (inputs.get("directDensityScaleGPerCm3") is None) != (inputs.get("massUnitG") is None)
        and inputs.get("targetMdotKgPerS") is None
        and inputs.get("targetMdotEdd") is None
        and inputs.get("radiativeEfficiencyEta") is None
        and inputs.get("mdotCode") is None
        and not str(inputs.get("mdotCodeProvenance", "")).strip()
        and derived.get("eddingtonMdotGPerS") is None
        and derived.get("physicalMdotGPerS") is None
        and derived.get("physicalMdotKgPerS") is None
        and derived.get("physicalMdotEddRatio") is None
    )
if not (
    units.get("schema") == "physicalUnitsV1"
    and units.get("requestedMode") == "calibrated"
    and units.get("calibrated") is True
    and units.get("missingRequiredInputs") == []
    and units.get("rendererConsumesPhysicalUnits") is False
    and units.get("rendererConsumesPhysicalUnitScaleBridge") is True
    and units.get("rendererScaleBridgeABI") == "GRMHDPhysicalUnitsV1/96-byte/buffer5"
    and units.get("absoluteFluxClaimAllowed") is False
    and direct_contract
    and provenance.get("schema") == "grmhdVolumeProvenanceV1"
    and provenance.get("algorithm") == "sha256"
    and len(str(provenance.get("vol0SHA256", ""))) == 64
    and len(str(provenance.get("vol1SHA256", ""))) == 64
):
    raise SystemExit(
        "error: GRMHD metadata does not satisfy the strict physicalUnitsV1 sidecar contract"
    )
PY
}

GRMHD_NATIVE_SELECTION_REASON=""

grmhd_native_runtime_candidate() {
  local ignore_geometry="${1:-0}"
  GRMHD_NATIVE_SELECTION_REASON=""
  if [[ "$GRMHD_NATIVE_INPUT_TRANSFORMED" -ne 0 ]]; then
    GRMHD_NATIVE_SELECTION_REASON="the active HDF5 was perturbed or temporally blended"
    return 1
  fi
  if [[ "$GRMHD_SOURCE_FIDELITY_POLICY" != "source-faithful" ]]; then
    GRMHD_NATIVE_SELECTION_REASON="the source bridge is not source-faithful"
    return 1
  fi
  if [[ "$DISK_GRMHD_PHYSICAL_UNITS" != "calibrated" ||
        "$DISK_GRMHD_ELECTRON_MODEL" != "eht-r-beta-v1" ||
        "$DISK_GRMHD_VELOCITY_MODE" != "auto" ]]; then
    GRMHD_NATIVE_SELECTION_REASON="calibrated units, EHT R-beta closure, and exact HARM velocity semantics are not all active"
    return 1
  fi
  local covariant visible polarized bundle bundle_jacobian worldline background spin debug_mode key value
  covariant="$(swift_arg_value_or_default --grmhd-covariant-transfer auto)"
  visible="$(swift_arg_value_or_default --visible-mode off)"
  polarized="$(swift_arg_value_or_default --disk-polarized-rt off)"
  bundle="$(swift_arg_value_or_default --ray-bundle off)"
  bundle_jacobian="$(swift_arg_value_or_default --ray-bundle-jacobian off)"
  worldline="$(swift_arg_value_or_default --observer-worldline off)"
  background="$(swift_arg_value_or_default --background off)"
  spin="$(swift_arg_value_or_default --spin 0)"
  debug_mode="$(swift_arg_value_or_default --disk-grmhd-debug off)"
  if [[ "$ignore_geometry" -eq 0 ]]; then
    if [[ "$METRIC_VALUE" != "kerr" ]]; then
      GRMHD_NATIVE_SELECTION_REASON="native HARM transfer requires the Kerr metric"
      return 1
    fi
    if ! awk -v x="$spin" 'BEGIN { y=x+0.0; exit !(x != "" && y != 0.0 && y > -1.0 && y < 1.0) }'; then
      GRMHD_NATIVE_SELECTION_REASON="native HARM transfer requires a finite nonzero subextremal renderer spin"
      return 1
    fi
  fi
  case "$covariant" in auto|on|true|1|yes|strict|v1) ;; *)
    GRMHD_NATIVE_SELECTION_REASON="strict scalar covariant GRMHD transfer is disabled"
    return 1
  esac
  case "$visible" in off|false|0|no) ;; *)
    GRMHD_NATIVE_SELECTION_REASON="visible/surrogate transfer is active"
    return 1
  esac
  case "$polarized" in off|false|0|no) ;; *)
    GRMHD_NATIVE_SELECTION_REASON="polarized/Faraday transfer is outside format 2"
    return 1
  esac
  case "$bundle" in off|false|0|no) ;; *)
    GRMHD_NATIVE_SELECTION_REASON="ray-bundle sampling is outside format 2"
    return 1
  esac
  case "$bundle_jacobian" in off|false|0|no) ;; *)
    GRMHD_NATIVE_SELECTION_REASON="ray-bundle Jacobian sampling is outside format 2"
    return 1
  esac
  case "$worldline" in off|false|0|no) ;; *)
    GRMHD_NATIVE_SELECTION_REASON="observer-worldline/slow-light coupling is outside format 2"
    return 1
  esac
  case "$background" in off|none|false|0|no) ;; *)
    GRMHD_NATIVE_SELECTION_REASON="nonzero incident background radiance is outside format 2"
    return 1
  esac
  case "$debug_mode" in off|none|invariant-dense-count|invariant-separated-count|carter-dense-count|invariant-dense-correction|invariant-separated-correction|carter-dense-correction|coefficient-domain-excluded|magnetization-excluded) ;; *)
    GRMHD_NATIVE_SELECTION_REASON="the selected GRMHD debug view is outside scalar RT-COV-1b"
    return 1
  esac
  value="$(swift_arg_value_or_default --grmhd-branch-isolation off)"
  case "$value" in off|none) ;; *)
    GRMHD_NATIVE_SELECTION_REASON="GRMHD branch isolation is outside format 2"
    return 1
  esac
  value="$(swift_arg_value_or_default --grmhd-smooth-weight constant)"
  case "$value" in off|none|constant|legacy|baseline) ;; *)
    GRMHD_NATIVE_SELECTION_REASON="state-dependent GRMHD source weighting is outside format 2"
    return 1
  esac
  value="$(swift_arg_value_or_default --disk-precision-clouds off)"
  case "$value" in off|false|0|no) ;; *)
    GRMHD_NATIVE_SELECTION_REASON="procedural precision clouds are outside format 2"
    return 1
  esac
  value="$(swift_arg_value_or_default --motion-blur-samples 1)"
  if ! awk -v x="$value" 'BEGIN { exit !(x + 0.0 == 1.0) }'; then
    GRMHD_NATIVE_SELECTION_REASON="format 2 requires one instantaneous shutter sample"
    return 1
  fi

  for key in \
      --disk-grmhd-density-scale \
      --disk-grmhd-b-scale \
      --disk-grmhd-emission-scale \
      --disk-grmhd-absorption-scale \
      --disk-grmhd-vel-scale \
      --grmhd-transport-alpha-scale \
      --grmhd-smooth-emission-scale \
      --grmhd-cloud-emission-scale; do
    value="$(swift_arg_value_or_default "$key" 1.0)"
    if ! awk -v x="$value" 'BEGIN { exit !(x + 0.0 == 1.0) }'; then
      GRMHD_NATIVE_SELECTION_REASON="$key must equal exactly 1 for format 2"
      return 1
    fi
  done
  value="$(swift_arg_value_or_default --photosphere-rho-threshold 0.0)"
  if ! awk -v x="$value" 'BEGIN { exit !(x + 0.0 == 0.0) }'; then
    GRMHD_NATIVE_SELECTION_REASON="photosphere thresholding is outside format 2"
    return 1
  fi
  value="$(swift_arg_value_or_default --disk-precision-texture 0.0)"
  if ! awk -v x="$value" 'BEGIN { exit !(x + 0.0 == 0.0) }'; then
    GRMHD_NATIVE_SELECTION_REASON="procedural precision texture is outside format 2"
    return 1
  fi
  if [[ -n "$(swift_arg_value_or_default --disk-atlas '')" ]]; then
    GRMHD_NATIVE_SELECTION_REASON="a separate atlas source is active"
    return 1
  fi
  if [[ -n "$(swift_arg_value_or_default --disk-atlas-stack '')" ]]; then
    GRMHD_NATIVE_SELECTION_REASON="a temporal atlas stack is outside format 2"
    return 1
  fi
  for key in \
      --disk-cloud-coverage \
      --disk-cloud-optical-depth \
      --cloud-tau \
      --disk-cloud-porosity \
      --disk-cloud-shadow-strength \
      --bg-star-density \
      --bg-star-strength \
      --bg-nebula-strength; do
    value="$(swift_arg_value_or_default "$key" 0.0)"
    if ! awk -v x="$value" 'BEGIN { exit !(x + 0.0 == 0.0) }'; then
      GRMHD_NATIVE_SELECTION_REASON="$key must equal exactly 0 for format 2"
      return 1
    fi
  done
  # The native primitive path derives velocity, magnetic structure, and local
  # thermodynamics solely from the admitted HARM snapshot.  Procedural flow,
  # spiral, clump, and crescent controls are not part of that source contract.
  # Reject an explicitly/effectively non-neutral request before selection;
  # once selected, the caller also writes canonical zeroes into the renderer
  # argv so diagnostics cannot imply that an inert visual source was active.
  for key in \
      --disk-orbital-boost \
      --disk-radial-drift \
      --disk-turbulence \
      --disk-orbital-boost-inner \
      --disk-orbital-boost-outer \
      --disk-radial-drift-inner \
      --disk-radial-drift-outer \
      --disk-turbulence-inner \
      --disk-turbulence-outer \
      --pcd-structure-scale \
      --pcd-spiral-amp \
      --pcd-clump-contrast \
      --pcd-hot-crescent; do
    value="$(swift_arg_value_or_default "$key" 0.0)"
    if ! awk -v x="$value" 'BEGIN { exit !(x + 0.0 == 0.0) }'; then
      GRMHD_NATIVE_SELECTION_REASON="$key must equal exactly 0 for the native data-only source"
      return 1
    fi
  done
  GRMHD_NATIVE_SELECTION_REASON="eligible strict scalar fast-light configuration"
  return 0
}

grmhd_native_hdf5_structurally_eligible() {
  local source_path="$1"
  "$PYTHON_BIN" - "$source_path" <<'PY'
import math
import sys

import h5py
import numpy as np

path = sys.argv[1]

def decode(value):
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="strict").strip("\x00").strip()
    if isinstance(value, np.ndarray) and value.shape == ():
        return decode(value.item())
    return str(value).strip()

def scalar(h5, paths, required=True):
    values = [h5[name][()] for name in paths if name in h5]
    if not values:
        if required:
            raise ValueError("missing " + "/".join(paths))
        return None
    first = values[0]
    for value in values[1:]:
        if isinstance(first, (bytes, str)) or isinstance(value, (bytes, str)):
            if decode(first).upper() != decode(value).upper():
                raise ValueError("inconsistent " + "/".join(paths))
        elif not math.isclose(float(first), float(value), rel_tol=0.0, abs_tol=2.0e-12):
            raise ValueError("inconsistent " + "/".join(paths))
    return first

try:
    with h5py.File(path, "r") as h5:
        if "prims" not in h5 or "header/prim_names" not in h5:
            raise ValueError("missing prims or header/prim_names")
        prims = h5["prims"]
        if prims.ndim != 4 or prims.dtype.kind != "f" or prims.dtype.itemsize != 4:
            raise ValueError(f"prims must be a rank-4 float32 dataset, got {prims.shape}/{prims.dtype}")
        names = [decode(value).upper() for value in np.asarray(h5["header/prim_names"])]
        required = ["RHO", "UU", "U1", "U2", "U3", "B1", "B2", "B3"]
        if len(set(names)) != len(names) or any(name not in names for name in required):
            raise ValueError("primitive names are missing or duplicated")
        n1, n2, n3, nprim = (int(value) for value in prims.shape)
        declared = (
            int(scalar(h5, ("header/n1",))),
            int(scalar(h5, ("header/n2",))),
            int(scalar(h5, ("header/n3",))),
        )
        if declared != (n1, n2, n3) or nprim != len(names):
            raise ValueError("header/data shape mismatch")
        if int(scalar(h5, ("header/ng",))) != 0 or int(scalar(h5, ("header/numlevel",))) != 1:
            raise ValueError("ghost zones or multilevel/AMR are outside format 2")
        version = decode(scalar(h5, ("header/version",))).upper()
        if not version.startswith(("KHARMA", "IHARM")):
            raise ValueError(f"unpinned primitive convention {version!r}")
        chart_values = [
            decode(h5[name][()]).upper().replace("-", "_")
            for name in ("header/coordinates", "header/metric") if name in h5
        ]
        aliases = {"FUNKY_MODIFIED_KERR_SCHILD": "FMKS", "FUNKY_MODIFIED_KS": "FMKS"}
        chart_values = [aliases.get(value, value) for value in chart_values]
        if not chart_values or any(value != "FMKS" for value in chart_values):
            raise ValueError(f"format 2 requires FMKS, got {chart_values}")
        if "header/base" in h5:
            base = decode(h5["header/base"][()]).upper().replace("-", "_")
            if base not in {"KS", "KERR_SCHILD", "SPHERICAL_KERR_SCHILD", "SPHERICAL_KS"}:
                raise ValueError(f"format 2 requires spherical ingoing KS, got {base}")
        spin = float(scalar(h5, ("header/a", "header/geom/fmks/a")))
        gamma = float(scalar(h5, ("header/gam", "header/gamma")))
        if not (0.0 < abs(spin) < 1.0) or not (1.0 < gamma <= 2.0):
            raise ValueError("subextremal nonzero spin and gamma_fluid in (1,2] are required")
        dx = [
            float(scalar(h5, (f"header/geom/dx{i}", f"header/dx{i}")))
            for i in (1, 2, 3)
        ]
        for i in (1, 2, 3):
            value = float(scalar(h5, (f"header/geom/startx{i}", f"header/startx{i}")))
            if not math.isfinite(value):
                raise ValueError("nonfinite native-grid origin")
        if any(not math.isfinite(value) or value <= 0.0 for value in dx):
            raise ValueError("native-grid spacing must be finite and positive")
        if not math.isclose(n3 * dx[2], 2.0 * math.pi, rel_tol=0.0, abs_tol=2.0e-12):
            raise ValueError("native x3 span is not exactly 2pi")
        hslope = float(scalar(h5, ("header/geom/fmks/hslope", "header/hslope")))
        smooth = float(scalar(h5, ("header/geom/fmks/mks_smooth", "header/mks_smooth")))
        alpha = float(scalar(h5, ("header/geom/fmks/poly_alpha", "header/poly_alpha")))
        xt = float(scalar(h5, ("header/geom/fmks/poly_xt", "header/poly_xt")))
        rounded = round(alpha)
        if not (0.0 < hslope <= 1.0 and smooth >= 0.0 and xt > 0.0 and
                math.isclose(alpha, rounded, rel_tol=0.0, abs_tol=2.0e-12) and
                int(rounded) >= 2 and int(rounded) % 2 == 0):
            raise ValueError("FMKS parameters are outside the monotonic v1 domain")
    print(f"eligible {version} FMKS/SPHERICAL_KS float32 prims shape={(n1,n2,n3,nprim)}")
except Exception as exc:
    print(str(exc))
    raise SystemExit(1)
PY
}

grmhd_native_hdf5_source_spin() {
  local source_path="$1"
  "$PYTHON_BIN" - "$source_path" <<'PY'
import math
import sys

import h5py

with h5py.File(sys.argv[1], "r") as h5:
    values = [
        float(h5[name][()])
        for name in ("header/a", "header/geom/fmks/a")
        if name in h5
    ]
if not values or any(not math.isfinite(value) for value in values):
    raise SystemExit("missing/nonfinite native source spin")
spin = values[0]
if any(not math.isclose(spin, value, rel_tol=0.0, abs_tol=2.0e-12) for value in values[1:]):
    raise SystemExit("inconsistent native source spin metadata")
if not (0.0 < abs(spin) < 1.0):
    raise SystemExit("native source spin must be nonzero and subextremal")
print(format(spin, ".17g"))
PY
}

validate_grmhd_volume_cache_artifact() {
  local vol0_path="$1"
  local vol1_path="$2"
  local meta_path="$3"
  local source_path="$4"
  local expected_mode="$5"
  "$PYTHON_BIN" - "$ROOT_DIR" "$vol0_path" "$vol1_path" "$meta_path" "$source_path" "$expected_mode" <<'PY'
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

root, vol0, vol1, meta_path, source = map(Path, sys.argv[1:6])
mode = sys.argv[6]
root, vol0, vol1, meta_path, source = (p.resolve() for p in (root, vol0, vol1, meta_path, source))

def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()

def require(condition, message):
    if not condition:
        raise ValueError(message)

try:
    require(vol0.is_file() and vol1.is_file() and meta_path.is_file() and source.is_file(), "missing cache member")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    expected_format = (
        "grmhd_native_harm_dual_float4_v1" if mode == "native-v2"
        else "grmhd_dual_float4_v1"
    )
    require(meta.get("format") == expected_format, "wrong GRMHD cache format")
    require(Path(str(meta.get("vol0", ""))).resolve() == vol0, "vol0 path binding mismatch")
    require(Path(str(meta.get("vol1", ""))).resolve() == vol1, "vol1 path binding mismatch")
    r, phi, z = (int(meta.get(key, 0)) for key in ("r", "phi", "z"))
    expected_bytes = r * phi * z * 16
    require(r > 0 and phi > 0 and z > 0 and expected_bytes > 0, "invalid cache dimensions")
    if mode == "native-v2":
        primitive_order = ["RHO", "UU", "U1", "U2", "U3", "B1", "B2", "B3"]
        memory_order = ["x1", "x2", "x3", "channel"]
        grid = meta.get("nativeRuntimeGridV1", {})
        storage = meta.get("nativeStoragePolicyV1", {})
        source_format = meta.get("sourceFormat", {})
        source_contract = meta.get("sourceContract", {})
        native_shape = [z, phi, r]
        metal_extent = {"width": r, "height": phi, "depth": z}
        require(meta.get("width") == r and meta.get("height") == phi and meta.get("depth") == z, "native top-level extent mismatch")
        require(meta.get("memoryOrder") == memory_order and meta.get("nativeShape") == native_shape and meta.get("metalExtent") == metal_extent, "native top-level layout mismatch")
        require(meta.get("native3D") is True, "native3D admission is absent")
        require(meta.get("vol0Channels") == primitive_order[:4] and meta.get("vol1Channels") == primitive_order[4:], "native channel layout mismatch")
        require(grid.get("schema") == "GRMHDNativeGridV1" and grid.get("version") == 1 and grid.get("byteSize") == 128 and grid.get("provenanceKind") == 1, "native-grid ABI header mismatch")
        require(grid.get("primitiveOrderVersion") == 1 and grid.get("primitiveOrder") == primitive_order, "native primitive order mismatch")
        require([grid.get("n1"), grid.get("n2"), grid.get("n3")] == native_shape, "native-grid shape mismatch")
        require([grid.get("metalWidth"), grid.get("metalHeight"), grid.get("metalDepth")] == [r, phi, z], "native-grid Metal extent mismatch")
        require(grid.get("memoryOrder") == memory_order and grid.get("nativeShape") == native_shape and grid.get("metalExtent") == metal_extent, "native-grid layout metadata mismatch")
        require(grid.get("scalarEncoding") == "little-endian-float32-no-log", "native scalar encoding mismatch")
        for key in ("logEncoded", "floorsApplied", "clampsApplied", "smoothingApplied", "cropped", "resampled", "derivedFieldsStored"):
            require(grid.get(key) is False, f"native-grid forbidden transform is active: {key}")
        require(grid.get("chart") == "FMKS" and grid.get("baseCoordinates") == "SPHERICAL_KS", "native-grid chart mismatch")
        require(grid.get("uniformSingleLevel") is True and grid.get("ghostZones") == 0 and grid.get("periodicX3") is True, "native-grid level/periodicity mismatch")
        require(grid.get("fastLight") is True and grid.get("primitiveFirstClosure") is True and grid.get("sourceFieldsFaithful") is True, "native-grid source/closure admission mismatch")
        require(storage.get("schema") == "grmhdNativeStoragePolicyV1" and storage.get("scalarEncoding") == "little-endian-float32-no-log", "native storage policy is missing")
        for key in ("logEncoded", "floorsApplied", "clampsApplied", "smoothingApplied", "cropped", "resampled"):
            require(storage.get(key) is False, f"native storage forbidden transform is active: {key}")
        require(source_format.get("type") == "primitive_prims" and source_format.get("coordinates") == "FMKS" and source_format.get("baseCoordinates") == "SPHERICAL_KS", "native source-format chart mismatch")
        require(source_format.get("azimuthCoordinate") == "spherical ingoing Kerr-Schild phi_KS=x3", "native source azimuth convention mismatch")
        require(source_contract.get("formatFamily") == "KHARMA/IHARM" and source_contract.get("scientificMetadataComplete") is True, "native source contract is incomplete")
        require(source_contract.get("radius", {}).get("inputUnit") == "M=GM/c^2" and source_contract.get("radius", {}).get("outputUnit") == "r/r_s with r_s=2GM/c^2", "native source radius convention mismatch")
        require(math.isclose(float(source_contract.get("radius", {}).get("rToRs", math.nan)), float(grid.get("rToRs", math.nan)), rel_tol=0.0, abs_tol=2.0e-15), "native rToRs mismatch")
        scalars = [float(grid[key]) for key in (
            "startx1", "startx2", "startx3", "dx1", "dx2", "dx3",
            "sourceSpin", "rToRs", "hslope", "mksSmooth", "polyAlpha",
            "polyXt", "polyNorm", "gammaFluid", "rLow", "rHigh",
            "betaCritical", "gammaElectron", "gammaIon",
            "protonToElectronMassRatio", "x1CenterMin", "x1CenterMax",
            "x2CenterMin", "x2CenterMax",
        )]
        require(all(math.isfinite(value) for value in scalars), "native-grid contains nonfinite scalars")
        require(grid["dx1"] > 0 and grid["dx2"] > 0 and grid["dx3"] > 0 and 0 < abs(grid["sourceSpin"]) < 1 and grid["rToRs"] > 0, "native-grid coordinate scalar domain mismatch")
        require(0 < grid["hslope"] <= 1 and grid["mksSmooth"] >= 0 and grid["polyXt"] > 0, "native FMKS scalar domain mismatch")
        require(1 < grid["gammaFluid"] <= 2 and grid["rLow"] > 0 and grid["rHigh"] > 0 and grid["betaCritical"] > 0, "native closure scalar domain mismatch")
        rounded_alpha = round(grid["polyAlpha"])
        require(math.isclose(grid["polyAlpha"], rounded_alpha, rel_tol=0.0, abs_tol=2.0e-12) and rounded_alpha >= 2 and rounded_alpha % 2 == 0, "native FMKS polyAlpha is not an even integer")
        expected_poly_norm = 0.5 * math.pi / (1.0 + 1.0 / ((grid["polyAlpha"] + 1.0) * grid["polyXt"] ** grid["polyAlpha"]))
        expected_support = [
            grid["startx1"] + 0.5 * grid["dx1"],
            grid["startx1"] + (z - 0.5) * grid["dx1"],
            grid["startx2"] + 0.5 * grid["dx2"],
            grid["startx2"] + (phi - 0.5) * grid["dx2"],
        ]
        actual_support = [grid["x1CenterMin"], grid["x1CenterMax"], grid["x2CenterMin"], grid["x2CenterMax"]]
        require(math.isclose(grid["polyNorm"], expected_poly_norm, rel_tol=2.0e-13, abs_tol=2.0e-13), "native FMKS normalization mismatch")
        require(all(math.isclose(actual, expected, rel_tol=2.0e-13, abs_tol=2.0e-13) for actual, expected in zip(actual_support, expected_support)), "native-grid support mismatch")
        require(math.isclose(r * grid["dx3"], 2.0 * math.pi, rel_tol=2.0e-12, abs_tol=2.0e-12), "native x3 span mismatch")
    require(vol0.stat().st_size == expected_bytes and vol1.stat().st_size == expected_bytes, "volume byte count mismatch")
    provenance = meta.get("volumeProvenanceV1", {})
    require(provenance.get("schema") == "grmhdVolumeProvenanceV1", "missing volume provenance")
    require(provenance.get("vol0ByteCount") == expected_bytes and provenance.get("vol1ByteCount") == expected_bytes, "provenance byte count mismatch")
    vol0_sha, vol1_sha = digest(vol0), digest(vol1)
    require(provenance.get("vol0SHA256") == vol0_sha and provenance.get("vol1SHA256") == vol1_sha, "volume SHA mismatch")

    if mode == "native-v2":
        import h5py
        source_sha = digest(source)
        source_provenance = meta.get("sourceProvenanceV1", {})
        producer = meta.get("producerProvenanceV1", {})
        fidelity = meta.get("sourceFidelity", {})
        require(Path(str(meta.get("source", ""))).resolve() == source, "source path mismatch")
        require(meta.get("sourceSHA256") == source_sha, "source SHA mismatch")
        require(source_provenance.get("sourcePath") == str(source), "source provenance path mismatch")
        require(source_provenance.get("schema") == "grmhdNativeHDF5SourceProvenanceV1", "wrong source provenance schema")
        require(source_provenance.get("sourceByteCount") == source.stat().st_size, "source byte count mismatch")
        require(source_provenance.get("sourceSHA256") == source_sha, "source provenance SHA mismatch")
        require(source_provenance.get("primitiveDatasetPath") == "prims", "wrong primitive dataset path")
        require(source_provenance.get("primitiveNamesDatasetPath") == "header/prim_names", "wrong primitive-name path")
        require(source_provenance.get("primitiveOrder") == ["RHO", "UU", "U1", "U2", "U3", "B1", "B2", "B3"], "wrong primitive order")
        with h5py.File(source, "r") as h5:
            prims = h5["prims"]
            require(prims.dtype.kind == "f" and prims.dtype.itemsize == 4, "source prims is not float32")
            require(list(prims.shape) == source_provenance.get("primitiveDatasetShape"), "source prims shape mismatch")
            require(prims.dtype.str == source_provenance.get("primitiveDatasetDType"), "source prims dtype/provenance mismatch")
        require(fidelity.get("resolvedPolicy") == "source-faithful" and fidelity.get("sourceFieldsFaithful") is True and fidelity.get("postprocessModified") is False, "source-fidelity contract failed")
        require(fidelity.get("sampledPrimitiveFieldRepresentationExact") is False, "native sidecar must not claim mathematical exactness")
        require(fidelity.get("runtimePrimitiveFirstOrderingProven") is True, "actual-Metal primitive-first ordering attestation is absent")
        require(fidelity.get("runtimeNumericAgreementWithinDeclaredBinary32Tolerance") is True, "actual-Metal binary32 agreement attestation is absent")
        require(fidelity.get("runtimeMathematicalExactness") is False, "native sidecar makes a forbidden mathematical-exactness claim")

        expected_sources = {
            "builder": root / "Blackhole" / "scripts" / "build_grmhd_volumes.py",
            "contract": root / "docs" / "realism" / "native_hdf5_runtime_sampling_contract_v1.json",
            "validator": root / "scripts" / "validate_grmhd_native_runtime_metal.py",
            "binary64Oracle": root / "scripts" / "validate_grmhd_native_runtime_sampling.py",
            "integralMetal": root / "Blackhole" / "integral.metal",
            "volumeRTMetal": root / "Blackhole" / "Metal" / "volume_rt.metal",
            "grMathMetal": root / "Blackhole" / "Metal" / "gr_math.metal",
        }
        require(producer.get("schema") == "grmhdNativeProductProducerV1", "missing native producer provenance")
        require(producer.get("writeMode") == "x1-slab-temporary-hash-verify-atomic-replace-metadata-last", "unsafe native producer publication mode")
        for name in ("builder", "contract"):
            path = expected_sources[name].resolve()
            require(Path(str(producer.get(name + "Path", ""))).resolve() == path, f"{name} path mismatch")
            require(producer.get(name + "SHA256") == digest(path), f"{name} SHA mismatch")

        attestation = meta.get("runtimeMetalValidationV1", {})
        report_path = Path(str(attestation.get("reportPath", ""))).resolve()
        require(attestation.get("diagnosticProbeKernel") == "grmhdNativeRuntimeProbeV2", "actual-Metal diagnostic probe kernel is stale")
        require(attestation.get("diagnosticProbeVersion") == 2, "actual-Metal diagnostic probe version is stale")
        require(attestation.get("diagnosticProbeOutputStrideBytes") == 208, "actual-Metal diagnostic probe stride is stale")
        require(attestation.get("directRawEightPrimitiveReadbackPassed") is True, "actual-Metal raw primitive readback is absent")
        require(attestation.get("multidirectionTransportReadbackPassed") is True, "actual-Metal multidirection transport readback is absent")
        require(report_path.is_file(), "actual-Metal report is missing")
        require(attestation.get("reportByteCount") == report_path.stat().st_size, "actual-Metal report byte count mismatch")
        require(attestation.get("reportSHA256") == digest(report_path), "actual-Metal report SHA mismatch")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        require(report.get("schema") == "grmhdNativeRuntimeMetalValidationV1" and report.get("status") == "PASS-SCOPED" and report.get("passed") is True, "actual-Metal report did not pass")
        require(
            report.get("scientificPromotionPassed") is False
            and report.get("runtimePrimitiveFirstOrderingProven") is True
            and report.get("runtimeNumericAgreementWithinDeclaredBinary32Tolerance") is True
            and report.get("runtimeMathematicalExactness") is False,
            "actual-Metal claim boundary is invalid",
        )
        query_count = int(report.get("queryCount", 0))
        require(query_count >= 96 and query_count == int(attestation.get("queryCount", -1)), "actual-Metal query count is unbound")
        require(report.get("device", {}).get("rows") == query_count, "actual-Metal dispatch row count is unbound")
        probe_abi = report.get("diagnosticProbeABI", {})
        require(
            probe_abi.get("kernel") == attestation.get("diagnosticProbeKernel")
            and probe_abi.get("version") == attestation.get("diagnosticProbeVersion")
            and probe_abi.get("outputStrideBytes") == attestation.get("diagnosticProbeOutputStrideBytes")
            and probe_abi.get("inputStrideBytes") == 16
            and probe_abi.get("productionPackedParamsChanged") is False,
            "actual-Metal diagnostic probe ABI is unbound",
        )
        checks = report.get("checks", {})
        required_oracle_checks = {
            "actualMetalReadbackHeadersValid", "actualMetalReadbackFinite",
            "diagnosticProbeV2StrideMatches",
            "rawInterpolatedPrimitiveRHOMatchesBinary64Oracle",
            "rawInterpolatedPrimitiveUUMatchesBinary64Oracle",
            "rawInterpolatedPrimitiveU1MatchesBinary64Oracle",
            "rawInterpolatedPrimitiveU2MatchesBinary64Oracle",
            "rawInterpolatedPrimitiveU3MatchesBinary64Oracle",
            "rawInterpolatedPrimitiveB1MatchesBinary64Oracle",
            "rawInterpolatedPrimitiveB2MatchesBinary64Oracle",
            "rawInterpolatedPrimitiveB3MatchesBinary64Oracle",
            "rhoMatchesBinary64Oracle", "thetaeMatchesBinary64Oracle",
            "betaMatchesBinary64Oracle", "bMatchesBinary64Oracle",
            "bSquaredMatchesBinary64Oracle", "nativeCoordinateMappingMatches",
            "uKSMatchesBinary64Oracle", "bKSMatchesBinary64Oracle",
            "binary64TransportDirectionsAreNull",
            "nativeTransportRadialMatchesBinary64Oracle",
            "nativeTransportTangentialMatchesBinary64Oracle",
            "nativeTransportPolarMatchesBinary64Oracle",
            "nativeTransportNearBMatchesBinary64Oracle",
            "metalClosureInvariantsWithinTolerance",
            "oracleMutationDetected_close_vectors_before_interpolation",
            "oracleMutationDetected_close_thetae_before_interpolation",
        }
        mutation_names = [
            "axis_transpose", "channel_swap", "omit_x3_half_cell",
            "reverse_phi_shift", "theta_over_pi",
        ]
        require(all(checks.get(name) is True for name in required_oracle_checks), "actual-Metal oracle checks are incomplete")
        require(all(checks.get("metalMutationDetected_" + name) is True for name in mutation_names), "actual-Metal mutation checks are incomplete")
        require(all(value is True for value in checks.values()), "actual-Metal report contains a failed check")
        require(attestation.get("requiredMutationNames") == mutation_names, "actual-Metal mutation-name contract is unbound")
        product = report.get("product", {})
        require(Path(str(product.get("source", ""))).resolve() == source and product.get("sourceSHA256") == source_sha, "report/source mismatch")
        require(Path(str(product.get("vol0", ""))).resolve() == vol0 and product.get("vol0SHA256") == vol0_sha, "report/vol0 mismatch")
        require(Path(str(product.get("vol1", ""))).resolve() == vol1 and product.get("vol1SHA256") == vol1_sha, "report/vol1 mismatch")
        require(product.get("dimensions") == {"widthX3": r, "heightX2": phi, "depthX1": z}, "report dimensions mismatch")
        grid = meta.get("nativeRuntimeGridV1", {})
        require(math.isclose(float(product.get("sourceSpin", math.nan)), float(grid["sourceSpin"]), rel_tol=0.0, abs_tol=2.0e-7), "report/source spin mismatch")

        source_list = root / "scripts" / "renderer_product_pair_inputs.xcfilelist"
        require(source_list.is_file() and not source_list.is_symlink(), "renderer source-list is missing")
        source_entries = source_list.read_text(encoding="utf-8").splitlines()
        require(source_entries and all(source_entries), "renderer source-list is empty or contains blanks")
        prefix = "$(SRCROOT)/"
        relative_paths = []
        for entry in source_entries:
            require(entry.startswith(prefix), "invalid renderer source-list entry")
            relative = entry[len(prefix):]
            require(relative and not relative.startswith("../") and "/../" not in relative, "renderer source-list escapes the repository")
            relative_paths.append(relative)
        require(relative_paths == sorted(set(relative_paths)), "renderer source-list is not sorted/unique")
        aggregate = hashlib.sha256()
        for relative in relative_paths:
            renderer_source = root / relative
            require(renderer_source.is_file() and not renderer_source.is_symlink(), "renderer source-list member is missing/non-regular")
            aggregate.update(relative.encode("utf-8") + b"\0")
            aggregate.update(digest(renderer_source).encode("ascii") + b"\0")
            aggregate.update(str(renderer_source.stat().st_size).encode("ascii") + b"\n")
        pair_source = report.get("rendererProductPairSource", {})
        require(pair_source.get("schema") == "rendererProductPairSourceAggregateV1", "wrong renderer source-aggregate schema")
        require(pair_source.get("sourceSelection") == "renderer-product-pair-xcfilelist-v1", "wrong renderer source selection")
        require(pair_source.get("sourceFileCount") == len(relative_paths), "renderer source file count mismatch")
        require(pair_source.get("sourceAggregateSHA256") == aggregate.hexdigest(), "renderer source aggregate is stale")
        require(Path(str(pair_source.get("sourceListPath", ""))).resolve() == source_list.resolve(), "renderer source-list path mismatch")
        require(pair_source.get("sourceListSHA256") == digest(source_list), "renderer source-list SHA mismatch")
        require(attestation.get("rendererSourceFileCount") == len(relative_paths), "sidecar renderer source count mismatch")
        require(attestation.get("rendererSourceAggregateSHA256") == aggregate.hexdigest(), "sidecar renderer source aggregate is stale")

        artifacts = report.get("artifacts", {})
        for name in ("contract", "validator", "binary64Oracle", "integralMetal", "volumeRTMetal", "grMathMetal"):
            expected = expected_sources[name]
            artifact = artifacts.get(name, {})
            require(Path(str(artifact.get("path", ""))).resolve() == expected.resolve(), f"{name} artifact path mismatch")
            require(artifact.get("sha256") == digest(expected), f"{name} artifact SHA mismatch")
        queries = artifacts.get("queries", {})
        query_path = Path(str(queries.get("path", ""))).resolve()
        require(query_path.is_file() and query_path.stat().st_size == query_count * 16 and queries.get("byteCount") == query_count * 16 and queries.get("sha256") == digest(query_path), "query corpus is missing or stale")

        values = (
            1, 128, 0xFF, 1,
            int(grid["n1"]), int(grid["n2"]), int(grid["n3"]), 1,
            float(grid["startx1"]), float(grid["startx2"]), float(grid["startx3"]), float(grid["sourceSpin"]),
            float(grid["dx1"]), float(grid["dx2"]), float(grid["dx3"]), float(grid["rToRs"]),
            float(grid["hslope"]), float(grid["mksSmooth"]), float(grid["polyAlpha"]), float(grid["polyXt"]),
            float(grid["gammaFluid"]), float(grid["rLow"]), float(grid["rHigh"]), float(grid["betaCritical"]),
            float(grid["gammaElectron"]), float(grid["gammaIon"]), float(grid["protonToElectronMassRatio"]), float(grid["polyNorm"]),
            float(grid["x1CenterMin"]), float(grid["x1CenterMax"]), float(grid["x2CenterMin"]), float(grid["x2CenterMax"]),
        )
        grid_sha = hashlib.sha256(struct.pack("<8I24f", *values)).hexdigest()
        require(artifacts.get("nativeGrid", {}).get("sha256") == grid_sha, "attested native-grid payload mismatch")
    print("valid")
except Exception as exc:
    print(f"invalid GRMHD cache: {exc}", file=sys.stderr)
    raise SystemExit(1)
PY
}

python_executable_exists() {
  local py="$1"
  if [[ "$py" == */* ]]; then
    [[ -x "$py" ]]
  else
    command -v "$py" >/dev/null 2>&1
  fi
}

python_has_module() {
  local py="$1"
  local module="$2"
  "$py" - "$module" <<'PY' >/dev/null 2>&1
import importlib
import sys

importlib.import_module(sys.argv[1])
PY
}

resolve_python_with_module() {
  local module="$1"
  local preferred="${BH_PYTHON:-}"
  local candidates=()
  local cand=""
  local seen="|"
  local resolved=""

  if [[ -n "$preferred" ]]; then
    if python_executable_exists "$preferred" && python_has_module "$preferred" "$module"; then
      printf '%s' "$preferred"
      return 0
    fi
    return 1
  fi

  candidates+=("python3" "python")
  candidates+=("$HOME/opt/anaconda3/bin/python3")
  candidates+=("/opt/homebrew/bin/python3")
  candidates+=("/usr/local/bin/python3")

  for cand in "${candidates[@]}"; do
    if [[ -z "$cand" || "$seen" == *"|$cand|"* ]]; then
      continue
    fi
    seen+="$cand|"
    if ! python_executable_exists "$cand"; then
      continue
    fi
    if python_has_module "$cand" "$module"; then
      resolved="$cand"
      break
    fi
  done

  if [[ -n "$resolved" ]]; then
    printf '%s' "$resolved"
    return 0
  fi
  return 1
}

ensure_h5py_python() {
  if python_has_module "$PYTHON_BIN" "h5py"; then
    return 0
  fi
  local resolved=""
  if resolved="$(resolve_python_with_module "h5py")"; then
    if [[ "$resolved" != "$PYTHON_BIN" ]]; then
      echo "info: selected python with h5py: $resolved" >&2
    fi
    PYTHON_BIN="$resolved"
    return 0
  fi
  if [[ -n "${BH_PYTHON:-}" ]]; then
    echo "error: BH_PYTHON does not provide h5py: $BH_PYTHON" >&2
  else
    echo "error: no python interpreter with h5py found for PLUTO/HDF5 preprocessing." >&2
  fi
  echo "hint: install h5py (python3 -m pip install h5py) or set BH_PYTHON to a compatible interpreter." >&2
  exit 2
}

apply_hdf5_ic_perturb() {
  local input_path="$1"
  local output_path="$2"
  local script_path="$SCRIPT_DIR/perturb_hdf5_initial_conditions.py"

  if [[ ! -f "$script_path" ]]; then
    echo "error: HDF5 IC perturb script not found: $script_path" >&2
    exit 2
  fi

  local cmd=(
    "$PYTHON_BIN" "$script_path"
    --input "$input_path"
    --output "$output_path"
    --seed "$DISK_IC_SEED_VAL"
    --amp "$DISK_IC_AMP_VAL"
    --scale "$DISK_IC_SCALE_VAL"
  )

  if [[ -n "$DISK_HDF5_R_KEY" ]]; then
    cmd+=(--r-key "$DISK_HDF5_R_KEY")
  fi
  if [[ -n "$DISK_HDF5_PHI_KEY" ]]; then
    cmd+=(--phi-key "$DISK_HDF5_PHI_KEY")
  fi
  if [[ -n "$DISK_HDF5_RHO_KEY" ]]; then
    cmd+=(--rho-key "$DISK_HDF5_RHO_KEY")
  fi
  if [[ -n "$DISK_HDF5_TEMP_KEY" ]]; then
    cmd+=(--temp-key "$DISK_HDF5_TEMP_KEY")
  fi
  if [[ -n "$DISK_HDF5_VR_KEY" ]]; then
    cmd+=(--vr-key "$DISK_HDF5_VR_KEY")
  fi
  if [[ -n "$DISK_HDF5_VPHI_KEY" ]]; then
    cmd+=(--vphi-key "$DISK_HDF5_VPHI_KEY")
  fi

  "${cmd[@]}"
}

if ! python_executable_exists "$PYTHON_BIN"; then
  echo "error: python interpreter not found: $PYTHON_BIN" >&2
  echo "hint: set BH_PYTHON to a valid python executable path/name." >&2
  exit 2
fi

resolve_pluto_hdf5() {
  local root="$1"
  local env_path="${BH_PLUTO_HDF5:-}"
  local candidates=()
  if [[ -n "$env_path" ]]; then
    candidates+=("$env_path")
  fi
  candidates+=(
    "$root/pluto_snapshot.h5"
    "$root/pluto.h5"
    "$root/snapshot.h5"
    "$root/pluto/snapshot.h5"
    "$root/data/pluto/snapshot.h5"
  )
  local p=""
  for p in "${candidates[@]}"; do
    if [[ -n "$p" && -f "$p" ]]; then
      printf '%s' "$p"
      return 0
    fi
  done
  "$PYTHON_BIN" - "$root" <<'PY'
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
dirs = [root, root / "pluto", root / "data", root / "data" / "pluto"]
files = []
for d in dirs:
    if not d.exists():
        continue
    for p in d.rglob("*.h5"):
        if p.is_file():
            files.append(p.resolve())
if not files:
    print("", end="")
    raise SystemExit(0)

def rank(path: Path):
    name = path.name.lower()
    pri = 0 if "pluto" in name else 1
    return (pri, -path.stat().st_mtime)

best = sorted(set(files), key=rank)[0]
print(str(best), end="")
PY
}

show_help_source_models() {
  cat <<'USAGE'
Usage: ./run_pipeline.sh --source-model <model> [--presentation scientific|eye|camera-raw|camera-rendered|cinema] [--quality preview|hq]

Recommended source models:
  canonical-visible-disk-v1      Non-bolometric profile-5 visible surrogate; use thin-disk-visible-reference for science.
  slim-disk-visible-v1           Parametric slim-inspired surrogate; not a solved slim-disk or super-Eddington prediction.
  volumetric-visible-disk-v1     Analytic LTE-gray participating-medium surrogate; not evolved MRI, hydrostatic, exact, or slow-light.
  cinematic-physical-disk-v1     Non-bolometric profile-6 cinematic visible surrogate; not a scientific disk solution.
  physics-constrained-cinematic-disk-v1
                                  Non-bolometric profile-6 visible surrogate; not a scientific disk solution.
  grmhd-surrogate-disk-v1        Synthetic GRMHD-like preview disk; not real GRMHD data.
  mri-shearing-box-disk-v1       Axisymmetric local MRI statistics; no inferred global morphology; requires HDF5 or schema-v3 atlas.
  thin-disk-visible-reference    Clean analytic thin-disk reference, no texture/GRMHD perturbation.
  mri-eddy-thin-disk-v1          Thin reference + sheared, finite-lifetime MRI dissipation field for rotation videos (--disk-time).
  mri-eddy-volume-v1             Same field in a gray LTE |z|<=4H layer with porosity clumps, KS-chart volume transfer (experimental, no paper-grade).
  static-transfer-reference-v1   Motionless Schwarzschild thin-disk transfer diagnostic.
  grmhd-hot-flow-diagnostic      GRMHD-native optically thin hot-flow diagnostic.
  grmhd-temperature-flow-diagnostic
                                  3D GRMHD thermal visible volume RT diagnostic.

Physics candidates kept for controlled validation:
  grmhd-plasma-fluctuation-candidate
  grmhd-visible-disk-skin-candidate
  thin-luminous-layer-candidate

Relationship to legacy disk models:
  --source-model is the high-level workflow selector.
  --disk-model is a low-level legacy/procedural compatibility selector.
  Explicit --disk-model values are preserved and are not overwritten by source-model defaults.
  scientific/camera-raw describe presentation isolation; they never promote a source model.
  grmhd-surrogate-disk-v1 is synthetic and must be labeled as such in reports.
  mri-shearing-box-disk-v1 exposes local-box axisymmetric statistics, not a global MHD disk or morphology.

physics-constrained-cinematic-disk-v1 source controls:
  --pcd-density-exp <0.3..3.0>
  --pcd-emissivity-scale <0.1..5.0>
  --pcd-opacity-scale <0..6>
  --pcd-seed <n>
  --pcd-structure-scale <0.2..3.0>
  --pcd-spiral-amp <0..1>
  --pcd-spiral-pitch <0.5..14>
  --pcd-clump-contrast <0..1>
  --pcd-hot-crescent <0..1>

See also:
  ./run_pipeline.sh --help legacy
  ./run_pipeline.sh --help grmhd
USAGE
}

show_help_camera() {
  cat <<'USAGE'
Camera / interpreter options:
  --presentation {scientific|eye|camera-raw|camera-rendered|cinema}
  --look {linear|sensor-filmic|realistic|agx|filmic|hdr|structure}
  --exposure-mode {auto|fixed|photographic}
  --exposure-ev <ev>
  --camera-f-number <f>
  --camera-shutter <seconds|fraction>
  --camera-iso <iso>
  --photographic-calibration {photometric|legacy}
      photometric (default): ISO 12232 saturation-based absolute exposure.
      H = q*(pi/4)*L*t/N^2 with q=0.65, clipping at H_sat = 78/ISO, and scene
      luminance L = 683.002 * cameraLuminanceScale * CIE-Y cd/m^2.
      legacy: previous arbitrary 100*t*(ISO/100)/N^2 interpreter scale.
  --camera-luminance-scale <x>
      cd/m^2 per renderer CIE-Y unit bridge (default 1.0; the canonical
      visible spectral path is already SI W*m^-2*sr^-1).
  --motion-blur-samples <n>
      Shutter-time samples of the time-dependent source emission (1 = off,
      max 64). The exposure window is the physical --camera-shutter time
      mapped through t_flow = t * c / (sqrt(2) rs), using the same --bh-mass
      as spacetime and source physics (default M = 1e35 kg, whose Schwarzschild
      ISCO orbital period is ~23 s), so
      ordinary shutter speeds correctly freeze the disk and second-scale
      exposures smear the turbulent skin along the orbital shear.
  --motion-blur-time-lapse <x>
      Simulation-seconds per camera-second (default 1.0 = physical).
      Values > 1 compress disk evolution into the exposure; label such
      output as time-lapse, not a physical photograph.
  --taa-samples <n>
      Sub-pixel-jitter temporal anti-aliasing (1 = off, max 64). Traces n
      passes, each offset by a deterministic Halton(2,3) sub-pixel camera
      jitter, and averages the linear HDR radiance before a single tone-map.
      This is a camera-sampling/anti-aliasing choice only; per-ray geodesic
      physics is unchanged. N>1 auto-selects the --hdr-intermediate path.
  --eye-photometric {auto|on|off}
      Physically anchored human-eye observer for --presentation eye.
      The disk photosphere is at solar-surface-order luminance, so the
      honest chain is: neutral-density safe-viewing filter -> retinal
      adaptation -> Naka-Rushton photoreceptor response -> mesopic
      rod/cone (Purkinje) blending. Replaces histogram auto-exposure and
      display tone curves on the eye path.
  --eye-nd <density>            log10 safe-viewing attenuation (auto if unset;
                                solar-filter territory is ~ND4-5 here).
  --eye-adaptation <cd/m2>      Adaptation luminance override (auto: filtered
                                scene median).
  --eye-target-luminance <cd/m2>  Auto-ND target for the p99.5 scene luminance
                                (default 8000, bright-sky photopic).
  --eye-white-multiple <x>      Display white anchor as multiple of adaptation
                                luminance (default 8).
  --camera-photon-noise {auto|on|off}
      Photon-statistics sensor noise (auto: on for photographic+photometric
      with a profile that carries fullWellElectrons/pixelPitchMicrons/QE).
      Electrons per photosite follow the absolute exposure exactly:
      N_sat = min(QE * 11000 * pitch^2 * 78/ISO, fullWell); Poisson shot
      noise, read/dark/DSNU floor, PRNU, and hard ADC clip at saturation.
      Replaces the heuristic display-domain noise scalars.
  --camera-photon-scale <x>     Photon-per-lux-second scale tweak (default 1.0
                                = 11000 photons/um^2/lux-s broadband visible).
  --camera-diffraction <x>      Iris diffraction-spike energy fraction
                                (default by profile: cinema 0.020, photo 0.028,
                                json 0.024, scientific 0.010; 0 disables).
                                Spike count follows --camera-aperture-blades
                                (odd N -> 2N spikes), the core scale follows
                                the f-number, and lobes carry lambda-scaled
                                chromatic beading.
  --camera-focus-depth <scene-depth>
  --camera-dof-strength <x>
  --camera-aperture-blades <n>
  --camera-aperture-rotation <turns>  (1 turn = 2*pi radians)
  --camera-psf-sigma <px>
  --camera-flare <x>
  --camera-bloom <0..1>  (wide energy-conserving scatter, full-frame compose)
  --camera-bloom-radius <output-px>  (bloom core radius, default 24)
  --camera-read-noise <x>
  --camera-shot-noise <x>
  --camera-profile {ideal|scientific|cinema-digital|full-frame}
  --camera-profile-json <path>

Layer rule:
  Camera/interpreter options consume source radiance. They must not change disk
  density, emissivity, opacity, geodesics, redshift, or physical transfer.

Diagnostics:
  scripts/render_interpreter_stage_diagnostics.py writes raw_interpreter_input,
  tone_mapped_no_bloom, bloom_only, and final_rgb stage previews.
USAGE
}

show_help_grmhd() {
  cat <<'USAGE'
GRMHD / physical diagnostic options:
  --source-model grmhd-hot-flow-diagnostic
  --source-model grmhd-temperature-flow-diagnostic
  --disk-mode grmhd
  --disk-hdf5 <snapshot.h5>
  --disk-volume-hdf5 <snapshot.h5>
  --disk-grmhd-density-scale <x>
  --disk-grmhd-b-scale <x>
  --disk-grmhd-emission-scale <x>
  --disk-grmhd-absorption-scale <x>
  --disk-grmhd-vel-scale <x>
  --grmhd-covariant-transfer {auto|off|on}
      Strict scalar Stokes-I lane. Auto enables only for calibrated,
      source-faithful exact HARM primitive vectors in nonzero-spin Kerr with
      all GRMHD source/transport scales at 1, visible/polarized/ray-bundle
      paths disabled, and a zero photosphere threshold and
      zero-incident-radiance background. The verified input must have finite,
      positive Theta_e in every voxel. Cells with local sigma > 1 are first
      excluded by the separate magnetization policy. Of the remaining cells,
      Theta_e <= 3 or nu_emit <= nu_c is coefficient-domain excluded. The two
      disjoint exclusions are exposed through their own ledgers; no input
      clamp is allowed. Explicit on fails closed otherwise.
  --disk-grmhd-phi-contrast <x>
  --disk-grmhd-phi-contrast-max-ratio <x>

Physical-unit metadata sidecar:
  --disk-grmhd-units {auto|calibrated}
  --disk-grmhd-mdot-code <measured>
  --disk-grmhd-mdot-code-provenance <surface/time-average/sign convention>
  --disk-grmhd-rho0-g-cm3 <rho0>
      Direct Blacklight-style density normalization in g cm^-3.
  --disk-grmhd-m-unit-g <M_unit>
      Direct IPOLE-style mass normalization in g; rho0=M_unit/r_g^3.
  --disk-grmhd-composition fully-ionized-h-he
  --disk-grmhd-hydrogen-mass-fraction <X>
  calibrated requires --bh-mass, exactly one normalization basis (one Mdot
  target, rho0, or M_unit), X=1 fully ionized hydrogen, and explicit
  eht-r-beta-v1 R_low/R_high inputs. uToThetae is forbidden; fluid gamma is
  read from consistent HDF5 header/gam/header/gamma metadata or explicitly
  supplied. Mdot targets additionally require --eta,
  measured mdot_code, and provenance. Direct normalization forbids those Mdot
  inputs and leaves every Mdot-derived sidecar field null. The scale bridge is
  consumed by the strict renderer but never enables an absolute-flux, absolute
  Mdot, or general scientific-promotion claim.

Core debug maps:
  --disk-grmhd-debug optical_depth
  --disk-grmhd-debug optical_depth_wide
  --disk-grmhd-debug transfer-saturation
  --disk-grmhd-debug emissivity-pre-transfer
  --disk-grmhd-debug radiance-post-transfer
  --disk-grmhd-debug raw-radiance
  --disk-grmhd-debug raw-log
  --disk-grmhd-debug hit-mask
  --disk-grmhd-debug g
  --disk-grmhd-debug thetae
  --disk-grmhd-debug bmag
  --disk-grmhd-debug density/rho
  --disk-grmhd-debug samples
  --disk-grmhd-debug invalid
  --disk-grmhd-debug invariant-dense-count
  --disk-grmhd-debug invariant-dense-correction
  --disk-grmhd-debug coefficient-domain-excluded
  --disk-grmhd-debug magnetization-excluded

Visible GRMHD controls:
  --visible-mode {on|off}
  --visible-policy physical
  --visible-emission-model {blackbody|synchrotron|hybrid}
  --thermal-transfer-mode {auto|volume|tau-surface}
  --thin-photosphere {auto|on|off}
  --thin-limb-law {bolometric-linear-v1|grey-eddington-mono-v1}  (thin body visible limb law; mri-eddy source models default to grey-eddington-mono-v1, everything else bolometric)
  --corona-layer {auto|on|off}
  --grmhd-branch-isolation {off|smooth|cloud|body|skin|corona}

Rule:
  Physics diagnostics must remain visible without being hidden by camera effects.
USAGE
}

show_help_legacy() {
  cat <<'USAGE'
Legacy / compatibility options:
  --disk-model flow             Streamline/flow procedural disk.
  --disk-model procedural       Alias of flow.
  --disk-model noise            Alias of flow, preserved for old scripts.
  --disk-model perlin           Soft Perlin/cloud legacy disk.
  --disk-model legacy-feb24     Feb 24/25 raw Perlin disk/noise compose recovered from git history.
  --disk-model legacy-f552      F552-era procedural cloud disk recovered from git history.
  --disk-model perlin-classic   Alias of legacy-f552.
  --disk-model perlin-f552      Alias of legacy-f552.
  --disk-model flow-f552        Alias of legacy-f552 for old procedural-flow renders.
  --disk-model legacy-periodic-thin
                                Apr-2026 periodic thin-disk texture mode recovered from 93615c3.
  --disk-model legacy-936       Alias of legacy-periodic-thin.
  --disk-model perlin-ec7       EC7 crisp legacy Perlin disk.
  --disk-model perlin-legacy    Alias of perlin-ec7.
  --disk-model legacy-ec7       Alias of perlin-ec7.
  --disk-model legacy-grmhd-atlas
                                Legacy HDF5/GRMHD atlas disk; auto-builds a sample atlas when no
                                --disk-hdf5 or --disk-atlas is supplied.
  --disk-model atlas            2D atlas-backed legacy disk, requires --disk-atlas.
  --disk-model auto             Context-dependent default.

Legacy source selectors:
  --disk-source {flow|perlin|legacy-feb24|legacy-f552|legacy-periodic-thin|perlin-classic|perlin-ec7|atlas|hdf5|pluto}
  --disk-mode {thin|thick|precision|grmhd|auto}
  --disk-repr {2d|3d}

Old experiment selector:
  --science-regime <old-name> --experimental
  --science-regime legacy-bh-finish-grmhd
                                Replays the recovered bh_finish GRMHD recipe:
                                Kerr a=0.92, Illinois SANE a0 dump 05010,
                                visible blackbody volume RT, and state smooth
                                weighting. Presentation remains selectable with
                                --presentation scientific|eye|cinema.
  --science-regime legacy-thin-disk-preset-default
                                Replays thin_disk_preset_default.png from the
                                old DNGR volume preset comparison: dngr-volume,
                                thin-disk camera preset, Kerr a=0.92, and eye
                                presentation. It changes only source/geometry
                                selection, not camera/interpreter code.

Old aliases still accepted for reproduction:
  dngr-thin, interstellar-thin, gargantua-thin
  dngr-flow, interstellar-flow, photosphere-flow
  dngr-volume, interstellar-volume, photosphere-volume
  plausible-disk-v1, thin-plausible-disk

Compatibility rule:
  Legacy disk models are not recommended scientific source models, but they must
  remain functional and distinct where historically distinct. Validate them with
  a fixed-camera render matrix and image hashes for flow/perlin/legacy-f552/perlin-ec7.
USAGE
}

show_help_advanced() {
  cat <<'USAGE'
Advanced options:
  Geometry:
    --preset --camX --camY --camZ --fov --roll --metric --spin
    --geodesic-integrator <legacy|cartesian-ks-candidate>
    --kerr-chart <auto|bl|ks>  Kerr thin-surface ray chart. auto (default) = outgoing
                           Cartesian Kerr-Schild (regular on the polar axis) for Kerr
                           razor-thin renders; Boyer-Lindquist for paper-grade admission,
                           observer worldlines, volume/GRMHD sources and the KS candidate.
                           bl / ks force a chart.
    --kerr-substeps --kerr-tol --kerr-escape-mult
    --h <Delta-lambda/M>  Dimensionless affine step in geometrized M=GM/c^2 units;
                          Schwarzschild converts it with t_g=GM/c^3.
    cartesian-ks-candidate is a default-off, source-free outgoing-KS terminal
    diagnostic. It requires Kerr, --kerr-tol 1e-6, --observer-frame static,
    scientific/physical presentation, background off, ray-terminal
    diagnostics, and --debug so CollisionInfo64 terminal/invariant evidence
    is retained.

Disk physics:
    --disk-mode --disk-physics --disk-physics-mode
    --mdot-edd --eta --fcol --thick-scale --cloud-tau --nu-obs-hz --rt-steps
    --disk-plunge-floor --disk-thick-scale --disk-color-factor
    --disk-returning-rad --disk-return-bounces --disk-rt-steps
    --disk-scattering-albedo --disk-precision-texture
    --disk-precision-clouds --disk-cloud-coverage --disk-cloud-optical-depth
  Claim boundary:
    thick = puffed-thin phenomenological geometry, not a solved thick disk.
    precision = analysis-oriented composite surrogate; the name is not a
                convergence or scientific-promotion claim.

Observer worldline (OBS-WORLDLINE-1, scoped production path):
    --observer-worldline <off|static|circular-prograde|circular-retrograde|freefall|accelerated>
    --observer-shutter <global|rolling>
    --observer-start-proper-seconds <proper seconds>
    --observer-shutter-proper-seconds <proper seconds>
    --observer-shutter-samples <1...16>
    --observer-row-delay-proper-seconds <proper seconds>
    --observer-source-timing <fast-light|slow-light>
    --observer-worldline-omega <1/M>
    --observer-transport-step-m <Delta-tau/M>
    --observer-worldline-readback <json>
    --observer-worldline-radiance-out <float32x4>
  Fast-light production retraces one frozen, observer-independent physical thin
  source at every proper-time shutter event. The narrow slow-light path admits
  only the stationary analytic Page-Thorne thin surface, evaluates its first
  disk event at signed emission coordinate time, and remains PASS-SCOPED rather
  than a general dynamic slow-light promotion. Disk atlases, returning
  radiation, volume/GRMHD sources, and warm --serve fail closed. All timing
  modes require background off and reject unset/invalid/step-limit/
  adaptive-reject ray terminals.
  The three *-proper-seconds inputs are SI proper seconds and are divided by
  t_g=GM/c^3 internally. Only --observer-transport-step-m is in Delta-tau/M.

Data bridges:
    --disk-atlas --disk-atlas-stack --disk-hdf5 --disk-pluto --disk-volume-hdf5
    --disk-volume-r --disk-volume-phi --disk-volume-z --disk-volume-z-max
    --disk-vol0 --disk-vol1 --disk-meta
    --grmhd-covariant-transfer {auto|off|on}

Render/runtime:
    --ssaa --tile-size --debug --collisions-out --scientific-master-out
    --compose-hdr-in --verify-ref --verify-out --stokes-out

Use topic help for focused workflows:
  ./run_pipeline.sh --help source-models
  ./run_pipeline.sh --help camera
  ./run_pipeline.sh --help grmhd
  ./run_pipeline.sh --help legacy
USAGE
}

show_help_topic() {
  local topic="$(printf '%s' "${1:-}" | tr '[:upper:]' '[:lower:]')"
  case "$topic" in
    source|sources|source-model|source-models)
      show_help_source_models
      ;;
    camera|interpreter|presentation)
      show_help_camera
      ;;
    grmhd|physics)
      show_help_grmhd
      ;;
    legacy|compat|compatibility)
      show_help_legacy
      ;;
    advanced|all|full)
      show_help_advanced
      ;;
    ""|public|recommended)
      show_help
      ;;
    *)
      echo "error: unknown help topic '$topic'" >&2
      echo "valid topics: source-models, camera, grmhd, legacy, advanced" >&2
      exit 2
      ;;
  esac
}

show_help() {
  cat <<'USAGE'
Usage: ./run_pipeline.sh [recommended options]

Recommended workflow:
  ./run_pipeline.sh \
    --source-model canonical-visible-disk-v1 \
    --presentation scientific \
    --quality preview \
    --width 1280 --height 720 \
    --output /private/tmp/blackhole.png

Public options:
  --source-model <model>        High-level source workflow.
  --quality {preview|hq}        Source/render quality preset.
  --width <px>                  Output width.
  --height <px>                 Output height.
  --output <path>               Final PNG/PPM output path.
  --presentation {scientific|eye|camera-raw|camera-rendered|cinema}
  --look <look>                 e.g. linear, sensor-filmic, realistic.
  --exposure-mode {auto|fixed|photographic}
  --camera-f-number <f>         Photographic aperture.
  --camera-shutter <s|1/s>      Photographic shutter time.
  --camera-iso <iso>            Photographic sensitivity.
  --photographic-calibration {photometric|legacy}  Photometric-formula vs legacy mapping; source calibration is separate.
  --camera-luminance-scale <x>  Configured cd/m^2 mapping per renderer CIE-Y unit; not source calibration.
  --disk-grmhd-debug <map>      Physics diagnostic map, e.g. optical_depth.
  --science-certification {none|paper-grade}
                                Signed scoped admission, independent of presentation.
  --paper-grade                 Alias for paper-grade certification.
  --promotion-ledger <path>     Canonical authority-store ledger; omit together
                                with its signature to use the pinned default.
  --science-evidence-signature <path>
                                Exact-ledger-byte Ed25519 signature envelope.
  --claim-profile <id>          Required scoped scientific claim.

Help topics:
  --help source-models          Recommended source model registry.
  --help camera                 Eye/camera/interpreter controls.
  --help grmhd                  GRMHD diagnostics, promotion gates, and controls.
  --help legacy                 Legacy disk-model compatibility layer.
  --help advanced               Low-level runtime/data/debug options.

Layer rule:
  Source physics builds radiance first. Scientific/eye/cinema presentations
  interpret that radiance afterward and must not hide physical defects.
  Scientific means a linear audit presentation, not source-model promotion.
  The tracked paper-grade default is currently BLOCKED and fails before build,
  source preparation, render, or output mutation. A valid ledger remains scoped
  and never grants whole-renderer promotion.
USAGE
  return 0
  cat <<'USAGE'
Usage: ./run_pipeline.sh [options]

One-command pipeline:
1) Build and run Swift/Metal renderer
2) Compose final image (GPU Metal or Python)
3) Save final image (PNG default)

Routing rules:
- Shared: --width --height --rcp
- Spin range: --spin [-0.999, 0.999] (negative = retrograde orbit convention)
- Public source interface: --source-model {canonical-visible-disk-v1|slim-disk-visible-v1|volumetric-visible-disk-v1|cinematic-physical-disk-v1|physics-constrained-cinematic-disk-v1|grmhd-surrogate-disk-v1|mri-shearing-box-disk-v1|thin-disk-visible-reference|mri-eddy-thin-disk-v1|static-transfer-reference-v1|grmhd-hot-flow-diagnostic|grmhd-temperature-flow-diagnostic} --presentation {scientific|eye|camera-raw|camera-rendered|cinema} --quality {preview|hq}
- Presentation-only validation: --compose-hdr-in <float4-linear32-file> --width <w> --height <h> --presentation {scientific|eye|camera-raw|camera-rendered|cinema}
- Legacy/debug source families are hidden from the recommended surface. Use --science-regime <old-name> --experimental only when reproducing an old experiment.
- Swift-only observer event: --observer-frame <legacy|static|zamo|circular-prograde|circular-retrograde|custom-boost> --observer-boost-base <static|zamo> --observer-beta-r <beta> --observer-beta-theta <beta> --observer-beta-phi <beta>
- Swift-only: --preset --camX --camY --camZ --fov --roll --diskH --maxSteps/--max-steps --h --metric --spin --kerr-substeps --kerr-tol --kerr-escape-mult --kerr-radial-scale --kerr-azimuth-scale --kerr-impact-scale --disk-time --disk-orbital-boost --disk-radial-drift --disk-turbulence --disk-orbital-boost-inner --disk-orbital-boost-outer --disk-radial-drift-inner --disk-radial-drift-outer --disk-turbulence-inner --disk-turbulence-outer --disk-flow-step --disk-flow-steps --disk-mdot-edd --disk-radiative-efficiency --disk-mode --disk-physics --disk-physics-mode --mdot-edd --eta --fcol --thick-scale --cloud-tau --nu-obs-hz --rt-steps --disk-plunge-floor --disk-thick-scale --disk-color-factor --disk-returning-rad --disk-return-bounces --disk-rt-steps --disk-scattering-albedo --disk-precision-texture --disk-precision-clouds --disk-cloud-coverage --disk-cloud-optical-depth --disk-cloud-porosity --disk-cloud-shadow-strength --thin-limb-law --disk-model --disk-atlas --disk-atlas-width --disk-atlas-height --disk-atlas-temp-scale --disk-atlas-density-blend --disk-atlas-vr-scale --disk-atlas-vphi-scale --disk-atlas-r-min --disk-atlas-r-max --disk-atlas-r-warp --disk-volume --disk-spectral-volume --disk-volume-r --disk-volume-phi --disk-volume-z --disk-volume-tau-scale --disk-volume-hdf5 --disk-volume-out --disk-volume-nr --disk-volume-nphi --disk-volume-nz --disk-volume-z-max --disk-vol0 --disk-vol1 --disk-meta --disk-nu-obs-hz --disk-grmhd-density-scale --disk-grmhd-b-scale --disk-grmhd-emission-scale --disk-grmhd-absorption-scale --disk-grmhd-vel-scale --grmhd-covariant-transfer --disk-grmhd-debug --disk-grmhd-phi-contrast --disk-grmhd-phi-contrast-max-ratio --disk-polarized-rt --disk-pol-frac --disk-faraday-rot --disk-faraday-conv --visible-mode --visible-policy --visible-samples --visible-emission-model --visible-synch-alpha --visible-synch-scale --visible-kappa --grmhd-branch-isolation --grmhd-transport-alpha-scale --grmhd-smooth-emission-scale --grmhd-cloud-emission-scale --pcd-density-exp --pcd-emissivity-scale --pcd-opacity-scale --pcd-seed --pcd-structure-scale --pcd-spiral-amp --pcd-spiral-pitch --pcd-clump-contrast --pcd-hot-crescent --thin-photosphere --thin-h-over-r-base --thin-h-over-r-inner --thin-h-over-r-outer --thin-radial-taper --thin-weight-power-emission --thin-weight-power-absorption --corona-layer --corona-h-over-r --corona-weight-power --thermal-transfer-mode --teff-model --teff-T0 --teff-r0 --teff-p --bh-mass --mdot --r-in --photosphere-rho-threshold --ray-bundle --ray-bundle-jacobian --ray-bundle-jacobian-strength --ray-bundle-footprint-clamp --trace-hdr-direct --exposure-mode --exposure-ev --presentation-mode/--presentation --camera-model --camera-profile --camera-profile-json --realism-profile --camera-psf-sigma --camera-read-noise --camera-shot-noise --camera-flare --camera-f-number --camera-iso --camera-shutter --photographic-calibration --camera-luminance-scale --motion-blur-samples --motion-blur-time-lapse --eye-photometric --eye-nd --eye-adaptation --eye-target-luminance --eye-white-multiple --camera-photon-noise --camera-photon-scale --camera-diffraction --camera-focus-depth --camera-dof-strength --camera-aperture-blades --camera-aperture-rotation --background --bg-stars --bg-star-density --bg-star-strength --bg-nebula-strength --sky-catalog --sky-catalog-gain --ssaa-integrate --realism-debug --science-regime
- Ray bundle values: --ray-bundle {off|on|jacobian}; legacy override: --ray-bundle-jacobian {off|on}
- Disk model values: --disk-model {flow|perlin|legacy-feb24|legacy-f552|legacy-periodic-thin|perlin-ec7|legacy-grmhd-atlas|atlas|auto} (aliases: procedural, legacy-raw, perlin-classic, perlin-f552, legacy-936)
- Disk mode values: --disk-mode {thin|thick|precision|grmhd|auto} (legacy: --disk-physics-mode)
  - profile override: --disk-physics {legacy|thin|thick|eht}
  - thick: puffed-thin phenomenological geometry with prescribed plunge emission/kinematics; not a solved thick disk
  - precision: analysis-oriented composite surrogate; the name does not establish convergence or scientific promotion
  - auto: precision alias with diskH-adaptive thin/puffed-thin phenomenological defaults
- Disk representation selector: --disk-repr {2d|3d}
- Disk source selector: --disk-source {flow|perlin|legacy-feb24|legacy-f552|legacy-periodic-thin|perlin-classic|perlin-ec7|atlas|hdf5|pluto}
  - 2d + {perlin|legacy-feb24|legacy-f552|legacy-periodic-thin|perlin-classic|perlin-ec7|atlas|hdf5|pluto}: textured/atlas path (hdf5/pluto auto-bridge to atlas)
  - 3d + {flow|hdf5|pluto}: analytic participating-medium surrogate or GRMHD diagnostic path, depending on mode/data
- Precision texture controls: --disk-returning-rad <0..1> (experimental, default off) --disk-return-bounces <1..4> (multi-bounce geometric approximation) --disk-rt-steps <0..32> --disk-scattering-albedo <0..1> --disk-precision-texture <0..1>
- Precision cloud controls: --disk-precision-clouds {on|off} --disk-cloud-coverage <0..1> --disk-cloud-optical-depth <0..12> --disk-cloud-porosity <0..1> --disk-cloud-shadow-strength <0..1>
- Precision compatibility mode uses the GPU runtime path automatically; this routing is not a promotion claim.
- Atlas auto path: in non-precision mode, when --disk-model atlas is set and --disk-atlas is omitted, auto-search order is BH_DISK_ATLAS, ./disk_atlas.bin, /tmp/stage3_ab/disk_atlas.bin
- Temporal atlas stack: --disk-atlas-stack <manifest.json> loads periodic frames in [0,1); --disk-time selects the initial interpolated phase and warm serve accepts `time <phase>` updates.
- Compose controls: --chunk --spectral-step --exposure --exposure-samples --dither --inner-edge-mult --look --presentation-mode/--presentation --camera-model --camera-profile --camera-profile-json --realism-profile --camera-psf-sigma --camera-read-noise --camera-shot-noise --camera-flare --camera-f-number --camera-iso --camera-shutter --photographic-calibration --camera-luminance-scale --motion-blur-samples --motion-blur-time-lapse --eye-photometric --eye-nd --eye-adaptation --eye-target-luminance --eye-white-multiple --camera-photon-noise --camera-photon-scale --camera-diffraction --camera-focus-depth --camera-dof-strength --camera-aperture-blades --camera-aperture-rotation --background --bg-stars --bg-star-density --bg-star-strength --bg-nebula-strength --sky-catalog --sky-catalog-gain --ssaa-integrate --realism-debug --compose-hdr-in
  - look options: balanced(default), realistic, interstellar, eht, thin-disk, agx/filmic, hdr, structure
  - presentation modes: --presentation-mode {legacy,scientific,eye,camera-raw,camera-rendered,cinema} (alias: --presentation)
  - recommended source models: --source-model {canonical-visible-disk-v1,slim-disk-visible-v1,volumetric-visible-disk-v1,cinematic-physical-disk-v1,physics-constrained-cinematic-disk-v1,grmhd-surrogate-disk-v1,mri-shearing-box-disk-v1,thin-disk-visible-reference,mri-eddy-thin-disk-v1,static-transfer-reference-v1,grmhd-hot-flow-diagnostic,grmhd-temperature-flow-diagnostic}
    canonical-visible-disk-v1 = physics-informed visible surrogate with a non-bolometric hot-skin/corona branch budget; slim-disk-visible-v1 = parametric slim-inspired surrogate, not a solved slim disk; volumetric-visible-disk-v1 = analytic LTE-gray participating-medium surrogate, not evolved MRI or slow light; mri-shearing-box-disk-v1 = axisymmetric local shearing-box statistics over an analytic thin-disk backbone, with no inferred global phase or morphology; thin-disk-visible-reference = analytic Kerr thin-disk reference with procedural/GRMHD texture disabled; mri-eddy-thin-disk-v1 = the same NT backbone with a declared mean-flux-preserving log-normal MRI dissipation field (sheared finite-lifetime waves advected by Kerr Omega, retarded time) for rotation videos, not a simulation; static-transfer-reference-v1 = motionless Schwarzschild thin-disk transfer diagnostic with orbital/radial/turbulent source motion disabled; grmhd-hot-flow-diagnostic = GRMHD-native optically thin hot-flow structure diagnostic; grmhd-plasma-fluctuation-candidate = named alias for the optically thin GRMHD plasma fluctuation path, useful when cloud-like structure should come from synchrotron/hot-flow physics rather than procedural texture; grmhd-visible-disk-skin-candidate = visible photospheric disk body plus positive GRMHD hot-skin emissivity, for film-visible disk tests without camera tricks; thin-luminous-layer-candidate = GRMHD visible thermal RT constrained to a thin tau-surface photosphere using existing layer weights; grmhd-temperature-flow-diagnostic = code-unit 3D GRMHD thermal visible diagnostic, not calibrated absolute radiative transfer. Scientific/camera-raw are presentation labels and do not promote any surrogate or diagnostic source.
  - legacy science regimes: --science-regime <old-name> --experimental. Old names remain for reproduction but are not recommended final source models.
  - camera profiles: --camera-profile {ideal,scientific,cinema-digital,full-frame}
  - custom camera profile: --camera-profile-json path/to/profile.json
  - realism profiles: --realism-profile {off,physical,physical-flow,canonical-visible-disk-v1,observational,cinematic}
  - realism debug maps: --realism-debug {off,g,raw-g,same-tetrad-g,ray-terminal,ray-terminal-diagnostics,schwarzschild-invariants,emissivity,beaming,photosphere,atmosphere,corona,perturbation,hdr}
    ray-terminal linear32 IDs: 1=disk-hit, 2=horizon-capture, 3=outer-escape, 4=invalid-state, 5=accepted-step-budget, 6=adaptive-rejection-guard (0=unset is a validation failure)
    ray-terminal-diagnostics linear32 RGB: final-r/r-escape, accepted-step-count, accumulated-affine-span (Delta-lambda/M)
    schwarzschild-invariants linear32 RGBA: max |2H/E^2| normalized by the Hamiltonian term sum, E-normalization (=1), physical L/E in the ray plane, terminal status
- PLUTO shortcut: --disk-pluto (auto-discover .h5, fallback to auto sample) or --disk-pluto-path <snapshot.h5>
- HDF5 auto bridge: --disk-hdf5 <snapshot.h5> [--disk-hdf5-out <atlas.bin>] [--disk-hdf5-r-to-rs <x>] [--disk-hdf5-kepler-gm <x>] [--disk-hdf5-theta-index <i>|--disk-hdf5-theta-average] [--disk-hdf5-density-log]
  - default atlas output is temporary and auto-cleaned; use --disk-hdf5-out to keep it
  - temporal bridge: --disk-hdf5-next <next.h5> --disk-hdf5-time-blend <0..1> (atlas path blends atlases; GRMHD volume path blends HDF5 state before volume build)
- HDF5 mapping preset: --disk-hdf5-preset {auto|pluto|grmhd-photosphere}
  - pluto preset defaults: r=x1v phi=x3v rho=rho vr=vx1 vphi=vx3 temp=prs (override with key args)
  - grmhd-photosphere builds a thin-surface atlas from vertically weighted GRMHD column/stress structure
- HDF5 atlas mode: --disk-hdf5-atlas-mode {slice|photosphere}
  - photosphere controls: --disk-hdf5-photosphere-h-over-r --disk-hdf5-photosphere-contrast --disk-hdf5-photosphere-max-ratio --disk-hdf5-photosphere-velocity-source {none|data} --disk-hdf5-photosphere-corona-mix <0..1> --disk-hdf5-photosphere-corona-h-over-r <x>
- HDF5 key overrides: --disk-hdf5-r-key --disk-hdf5-phi-key --disk-hdf5-rho-key --disk-hdf5-temp-key --disk-hdf5-u0-key --disk-hdf5-vr-key --disk-hdf5-vphi-key --disk-hdf5-vz-key --disk-hdf5-br-key --disk-hdf5-bphi-key --disk-hdf5-bz-key
- HDF5 theta key override: --disk-hdf5-theta-key
- HDF5 flow bridge: --disk-hdf5-flow (force direct flow-profile bridge; precision mode uses this path automatically)
- HDF5 volume bridge: --disk-volume-hdf5 <snapshot.h5> [--disk-volume-out <volume.bin>] [--disk-volume-nr <n>] [--disk-volume-nphi <n>] [--disk-volume-nz <n>] [--disk-volume-z-max <x>]
  - precision mode with --disk-hdf5/--disk-pluto auto-builds temporary disk volume when --disk-volume is not provided
- GRMHD volume bridge: --disk-mode grmhd --disk-hdf5 <snapshot.h5> [--disk-grmhd-nr <n>] [--disk-grmhd-nphi <n>] [--disk-grmhd-nz <n>] [--disk-grmhd-z-max <x>] [--disk-grmhd-r-warp <x>]
  - native 3D mapping control: --disk-grmhd-native-3d {auto|on|off}
  - wide primitive dumps are auto-cropped to the inner emissive radial range unless the prebuilt volume/meta is supplied
  - velocity interpretation: --disk-grmhd-velocity-mode {auto|beta|four-velocity}
  - electron temperature: --disk-grmhd-electron-model {auto|single-temp|r-beta|eht-r-beta-v1} [--disk-grmhd-electron-r-low <x>] [--disk-grmhd-electron-r-high <x>]
    r-beta remains a legacy diagnostic proxy. eht-r-beta-v1 is the pinned IPOLE/Blacklight formula and requires exact source-faithful HARM primitives.
  - physical-unit sidecar: --disk-grmhd-units {auto|calibrated} with exactly one basis: (--mdot/--mdot-edd + --disk-grmhd-mdot-code + provenance) or --disk-grmhd-rho0-g-cm3 <rho0> or --disk-grmhd-m-unit-g <M_unit>; all calibrated bases require X=1 fully-ionized hydrogen and explicit eht-r-beta-v1 R_low/R_high inputs (u-to-thetae is forbidden)
    Mdot calibration additionally requires authoritative --bh-mass, exactly one of --mdot <kg/s> or --mdot-edd, --eta, measured mdot_code, and provenance. Fluid gamma is read from consistent HDF5 metadata or an explicit override. The builder hashes the exact volume files; Swift verifies those hashes and Metal consumes rho0/composition/r_g segment scales through a separate buffer. Empirical emissivity/Faraday/electron physics remains diagnostic and absoluteFluxClaimAllowed stays false.
  - source-altering phi diagnostic: --disk-grmhd-phi-contrast <x> [--disk-grmhd-phi-contrast-max-ratio <x>] [--disk-grmhd-phi-residual-smooth <0..1>] [--disk-grmhd-phi-residual-smooth-passes <n>] [--disk-grmhd-rz-residual-smooth <0..1>] [--disk-grmhd-rz-residual-smooth-passes <n>]
    Public data-backed diagnostics require contrast=1 and both smoothing blends=0. Non-neutral filtering is reserved for explicitly phenomenological/legacy sources and is recorded as non-source-faithful metadata.
  - radial sampling: --disk-grmhd-r-warp <x> (<1 allocates more volume texels to the inner flow; default 0.65)
  - diagnostic map: --disk-grmhd-debug {off|rho|b2|jnu|inu|teff|g|y|peak|pol|thetae|sigma|beta-inv|speed|gamma|tau|optical_depth|alpha|samples|invalid|invariant-dense-count|invariant-dense-correction|coefficient-domain-excluded|magnetization-excluded|beaming|raw-radiance|raw-log|raw-radiance-detail|source-detail|emissivity-detail|radiance-post-transfer-detail|post-exposure|post-tonemap|source|tau1-r|tau1-depth|tau-wide|optical_depth_wide|alpha-wide|emission-radius|bmag|epsabs|abase|acool|jthermal|jthin|source-thermal|source-thin|branch-ratio|thin-weight|jthermal-weighted|emissivity-pre-transfer|thermal-alpha-pre|thermal-alpha-post|corona-weight|jthermal-cloud|thermal-cloud-ratio|ithermal|radiance-post-transfer|ithermal-cloud|ithermal-body|ithermal-corona|emission-layer|body-layer-gate|body-proxy|hit-mask|transfer-saturation|body-ratio|skin-body-balance|path|impact|flow-residual}
  - polarized GRRT controls: --disk-polarized-rt {on|off} --disk-pol-frac <0..1> --disk-faraday-rot <x> --disk-faraday-conv <x>
  - visible controls: --visible-mode {on|off} --visible-samples <N> --visible-emission-model {blackbody|synchrotron|hybrid} --visible-synch-alpha <a> --visible-synch-scale <x> --visible-kappa <kappa> --grmhd-branch-isolation {off|smooth|cloud|body|skin|corona} --grmhd-transport-alpha-scale <x> --grmhd-smooth-emission-scale <x> --grmhd-cloud-emission-scale <x> --thin-photosphere {auto|on|off} --thin-h-over-r-base <x> --thin-h-over-r-inner <x> --thin-h-over-r-outer <x> --corona-layer {auto|on|off} --corona-h-over-r <x> --corona-weight-power <x> --thermal-transfer-mode {auto|volume|tau-surface} --teff-model {parametric|thin-disk|nt|grmhd-hybrid} --teff-T0 <K> --teff-r0 <rs> --teff-p <p> --bh-mass <kg> --mdot <kg/s> [--r-in <rs>|0(auto)] [--photosphere-rho-threshold <rho>]
  - cool absorber controls (grmhd visible): --disk-cool-absorption {on|off} --disk-cool-dust-to-gas <0..0.2> --disk-cool-dust-kappa-v <cm2/g(dust)> --disk-cool-dust-beta <0..4> --disk-cool-dust-tsub <K> --disk-cool-dust-twidth <K> --disk-cool-gas-kappa0 <cm2/g> --disk-cool-gas-nu-slope <0..6> --disk-cool-clump-strength <0..2>
  - emits temporary vol0/vol1/meta and auto-wires --disk-vol0/--disk-vol1/--disk-meta to Swift
- HDF5 sample generator (Fishbone-Moncrief torus IC): --disk-hdf5-sample [--disk-hdf5-sample-out <snapshot.h5>] [--disk-hdf5-sample-nr <n>] [--disk-hdf5-sample-nth <n>] [--disk-hdf5-sample-nphi <n>]
  - optional FM params: --disk-hdf5-sample-spin --disk-hdf5-sample-r-in --disk-hdf5-sample-r-max-pressure --disk-hdf5-sample-n-poly --disk-hdf5-sample-target-beta --disk-hdf5-sample-rho-cut-frac --disk-hdf5-sample-perturb --disk-hdf5-sample-seed --disk-hdf5-sample-sigma-max
- HDF5 IC perturbation (seeded phenomenological initial condition): --disk-ic-amp <>=0> [--disk-ic-seed <int>] [--disk-ic-scale <cells>]
  - applies correlated perturbation to HDF5 fields before volume/flow bridge (seeded + reproducible)
- Python override: BH_PYTHON=<python> (default: auto-detect; PLUTO/HDF5 paths require h5py)
- Pipeline quality: --ssaa {1|2|4} (2=2x2, 4=4x4 supersampling)
- Swift memory: --tile-size <pixels> (optional, e.g. 512/1024)
- Swift trace queue: --trace-inflight <n> (trace command buffers in flight; default 2)
- Runtime path:
  - GPU compose is always used.
  - Intermediate buffers are managed automatically in memory by the Swift/Metal runtime.
  - High-resolution runs may fall back to tiled GPU buffers automatically; no file spill is used in the normal path.
  - --hdr-intermediate enables an explicit memory-priority HDR32 file intermediate fallback.
  - Large perlin-family or thick renders may auto-select the HDR32 intermediate fallback when debug collisions are not requested.
- Debug outputs:
  - --debug: keep collisions.bin (+meta) for inspection/analysis
  - --collisions-out <path>: optional explicit path for debug collision output; implies --debug
- Deprecated compatibility aliases are still accepted and ignored where possible:
  - --pipeline, --cpu-mixed, --gpu-only, --compose, --temp-collisions, --keep-collisions, --discard-collisions, --fast
- Default runtime keeps collision intermediates temporary/in-memory; use --debug to persist them.
- Intermediate artifacts are auto-managed by default (temporary files are created and cleaned automatically).
- Explicit output paths keep artifacts only when explicitly requested (e.g. --collisions-out, --disk-hdf5-out, --disk-hdf5-sample-out).
- Unknown options go to Swift by default.
- Use --py to forward the remaining args to Python.

Output controls:
- --output <path>: final image output path (PNG/PPM)
- --image-out <path>: alias of --output
- --scientific-master-out <path>: keep an HDR32 scientific-master intermediate and default to --presentation-mode scientific
- --compose-hdr-in <path>: compose an existing float4 linear32 HDR file through Metal presentation only
- --camera-raw-out <path>: write the legacy relative/percentile-calibrated Bayer surrogate; requires --presentation camera-raw and is not an absolute photon-count claim
- --collisions-out <path>: optional explicit intermediate path (advanced)
- --verify-ref <path>: reference image for post-render verification
- --verify-out <path>: optional JSON report path for verification metrics
- --verify-max-rmse <x>: optional verification fail threshold
- --verify-max-rel-l2 <x>: optional verification fail threshold
- --verify-mask-luma <0..1>: compare only pixels above reference luma threshold
- --stokes-out <path>: post-render Stokes(I,Q,U) diagnostic JSON
- --stokes-png <path>: optional polarization-fraction heatmap PNG
- --stokes-pol-frac <0..1>: intrinsic polarization fraction (default 0.25)
- --stokes-faraday <x>: Faraday depolarization strength (default 1.0)
- --stokes-pitch-deg <deg>: magnetic pitch angle for diagnostic model (default 10)
- --stokes-intensity-model {bolometric|monochromatic}: diagnostic intensity model (default bolometric)
- --stokes-nu-obs-hz <Hz>: observer frequency for monochromatic model (default 230e9)

Special mode:
- stage3-ab (or --stage3-ab): run stage-3 A/B automation in one shot
  - forwards remaining args to Blackhole/scripts/compare_stage3_ab.py
  - example: ./run_pipeline.sh stage3-ab --no-build --width 640 --height 640 --preset interstellar --metric kerr --spin 0.92 --atlas-r-warp 0.65

Example:
  ./run_pipeline.sh --width 1200 --height 1200 --preset interstellar --output blackhole_gpu.png
USAGE
}

STAGE3_AB_MODE=0
if [[ "$#" -gt 0 ]]; then
  for raw_arg in "$@"; do
    arg="$(normalize_dash "$raw_arg")"
    if [[ "$arg" == "stage3-ab" || "$arg" == "--stage3-ab" ]]; then
      STAGE3_AB_MODE=1
      break
    fi
  done
fi

if [[ "$STAGE3_AB_MODE" -eq 1 ]]; then
  COMPARE_STAGE3_SCRIPT="$SCRIPT_DIR/compare_stage3_ab.py"
  if [[ ! -f "$COMPARE_STAGE3_SCRIPT" ]]; then
    echo "error: stage3-ab helper script not found: $COMPARE_STAGE3_SCRIPT" >&2
    exit 2
  fi

  STAGE3_AB_ARGS=()
  for raw_arg in "$@"; do
    arg="$(normalize_dash "$raw_arg")"
    if [[ "$arg" == "stage3-ab" || "$arg" == "--stage3-ab" ]]; then
      continue
    fi
    STAGE3_AB_ARGS+=("$raw_arg")
  done

  log_section "Mode"
  log_item "stage3" "ab-report"
  log_item "script" "$COMPARE_STAGE3_SCRIPT"
  "$PYTHON_BIN" "$COMPARE_STAGE3_SCRIPT" --run-pipeline "$ROOT_DIR/Blackhole/run_pipeline.sh" "${STAGE3_AB_ARGS[@]}"
  exit $?
fi

while [[ "$#" -gt 0 ]]; do
  raw_arg="$1"
  shift
  arg="$(normalize_dash "$raw_arg")"

  case "$arg" in
    -h|--help)
      if [[ "$#" -gt 0 && "${1:-}" != --* ]]; then
        topic="$1"
        shift
        show_help_topic "$topic"
      else
        show_help
      fi
      exit 0
      ;;
    --py|--python)
      PY_MODE=1
      continue
      ;;
    --science-certification)
      need_value "$arg" "$@"
      SCIENCE_CERTIFICATION_COUNT=$((SCIENCE_CERTIFICATION_COUNT + 1))
      SCIENCE_CERTIFICATION_VALUE="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
      shift
      continue
      ;;
    --paper-grade)
      PAPER_GRADE_ALIAS_COUNT=$((PAPER_GRADE_ALIAS_COUNT + 1))
      SCIENCE_CERTIFICATION_VALUE="paper-grade"
      continue
      ;;
    --promotion-ledger)
      need_value "$arg" "$@"
      PROMOTION_LEDGER_COUNT=$((PROMOTION_LEDGER_COUNT + 1))
      PROMOTION_LEDGER_PATH="$1"
      shift
      continue
      ;;
    --science-evidence-signature)
      need_value "$arg" "$@"
      SCIENCE_EVIDENCE_SIGNATURE_COUNT=$((SCIENCE_EVIDENCE_SIGNATURE_COUNT + 1))
      SCIENCE_EVIDENCE_SIGNATURE_PATH="$1"
      shift
      continue
      ;;
    --claim-profile)
      need_value "$arg" "$@"
      CLAIM_PROFILE_COUNT=$((CLAIM_PROFILE_COUNT + 1))
      CLAIM_PROFILE_VALUE="$1"
      shift
      continue
      ;;
    --no-build)
      NO_BUILD=1
      continue
      ;;
    --collisions-out|--bin-out|--swift-output)
      need_value "$arg" "$@"
      COLLISIONS_OUT="$1"
      COLLISIONS_OUT_EXPLICIT=1
      shift
      continue
      ;;
    --image-out|--png-out|--py-output)
      need_value "$arg" "$@"
      IMAGE_OUT="$1"
      shift
      continue
      ;;
    --hdr-out|--linear32-out)
      need_value "$arg" "$@"
      LINEAR32_OUT="$1"
      LINEAR32_OUT_EXPLICIT=1
      shift
      continue
      ;;
    --camera-raw-out)
      need_value "$arg" "$@"
      CAMERA_RAW_OUT="$1"
      GPU_STREAM_LINEAR32=1
      HDR_INTERMEDIATE_REQUESTED=1
      shift
      continue
      ;;
    --camera-raw-format)
      need_value "$arg" "$@"
      CAMERA_RAW_FORMAT="$1"
      shift
      continue
      ;;
    --scientific-master-out)
      need_value "$arg" "$@"
      LINEAR32_OUT="$1"
      LINEAR32_OUT_EXPLICIT=1
      SCIENTIFIC_MASTER_REQUESTED=1
      HDR_INTERMEDIATE_REQUESTED=1
      shift
      continue
      ;;
    --science-regime|--render-regime)
      need_value "$arg" "$@"
      SCIENCE_REGIME_VALUE="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
      SCIENCE_REGIME_SET=1
      shift
      continue
      ;;
    --source-model)
      need_value "$arg" "$@"
      SOURCE_MODEL_VALUE="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
      SOURCE_MODEL_SET=1
      shift
      continue
      ;;
    --quality)
      need_value "$arg" "$@"
      SOURCE_QUALITY_VALUE="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
      SOURCE_QUALITY_SET=1
      shift
      continue
      ;;
    --experimental|--legacy-source-mode)
      EXPERIMENTAL_SOURCE_MODE=1
      continue
      ;;
    --debug-source-mode)
      need_value "$arg" "$@"
      DEBUG_SOURCE_MODE_VALUE="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
      EXPERIMENTAL_SOURCE_MODE=1
      shift
      continue
      ;;
    --output)
      need_value "$arg" "$@"
      out_path="$1"
      shift
      case "$out_path" in
        *.bin)
          echo "warn: --output *.bin is deprecated. Use --collisions-out for intermediates and --output for final image." >&2
          COLLISIONS_OUT="$out_path"
          COLLISIONS_OUT_EXPLICIT=1
          ;;
        *)
          IMAGE_OUT="$out_path"
          ;;
      esac
      continue
      ;;
    --verify-ref)
      need_value "$arg" "$@"
      VERIFY_REF="$1"
      shift
      continue
      ;;
    --verify-out)
      need_value "$arg" "$@"
      VERIFY_OUT="$1"
      shift
      continue
      ;;
    --verify-max-rmse)
      need_value "$arg" "$@"
      VERIFY_MAX_RMSE="$1"
      shift
      continue
      ;;
    --verify-max-rel-l2)
      need_value "$arg" "$@"
      VERIFY_MAX_REL_L2="$1"
      shift
      continue
      ;;
    --verify-mask-luma)
      need_value "$arg" "$@"
      VERIFY_MASK_LUMA="$1"
      shift
      continue
      ;;
    --stokes-out)
      need_value "$arg" "$@"
      STOKES_OUT="$1"
      shift
      continue
      ;;
    --stokes-png)
      need_value "$arg" "$@"
      STOKES_PNG="$1"
      shift
      continue
      ;;
    --stokes-pol-frac)
      need_value "$arg" "$@"
      STOKES_POL_FRAC="$1"
      shift
      continue
      ;;
    --stokes-faraday)
      need_value "$arg" "$@"
      STOKES_FARADAY="$1"
      shift
      continue
      ;;
    --stokes-pitch-deg)
      need_value "$arg" "$@"
      STOKES_PITCH_DEG="$1"
      shift
      continue
      ;;
    --stokes-intensity-model)
      need_value "$arg" "$@"
      STOKES_INTENSITY_MODEL="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
      shift
      continue
      ;;
    --stokes-nu-obs-hz)
      need_value "$arg" "$@"
      STOKES_NU_OBS_HZ="$1"
      shift
      continue
      ;;
    --disk-hdf5)
      need_value "$arg" "$@"
      DISK_HDF5_PATH="$1"
      shift
      continue
      ;;
    --disk-hdf5-next)
      need_value "$arg" "$@"
      DISK_HDF5_NEXT_PATH="$1"
      shift
      continue
      ;;
    --disk-hdf5-time-blend)
      need_value "$arg" "$@"
      DISK_HDF5_TIME_BLEND="$1"
      shift
      continue
      ;;
    --disk-volume)
      need_value "$arg" "$@"
      DISK_VOLUME_VALUE="$1"
      DISK_VOLUME_SET=1
      DISK_VOLUME_REQUESTED=1
      shift
      continue
      ;;
    --disk-vol0)
      need_value "$arg" "$@"
      DISK_VOL0_VALUE="$1"
      DISK_VOL0_SET=1
      DISK_VOLUME_REQUESTED=1
      shift
      continue
      ;;
    --disk-vol1)
      need_value "$arg" "$@"
      DISK_VOL1_VALUE="$1"
      DISK_VOL1_SET=1
      DISK_VOLUME_REQUESTED=1
      shift
      continue
      ;;
    --disk-meta)
      need_value "$arg" "$@"
      DISK_META_VALUE="$1"
      DISK_META_SET=1
      DISK_VOLUME_REQUESTED=1
      shift
      continue
      ;;
    --disk-volume-r)
      need_value "$arg" "$@"
      DISK_VOLUME_R_OVERRIDE="$1"
      DISK_VOLUME_REQUESTED=1
      shift
      continue
      ;;
    --disk-volume-phi)
      need_value "$arg" "$@"
      DISK_VOLUME_PHI_OVERRIDE="$1"
      DISK_VOLUME_REQUESTED=1
      shift
      continue
      ;;
    --disk-volume-z)
      need_value "$arg" "$@"
      DISK_VOLUME_Z_OVERRIDE="$1"
      DISK_VOLUME_REQUESTED=1
      shift
      continue
      ;;
    --disk-volume-tau-scale)
      need_value "$arg" "$@"
      DISK_VOLUME_TAU_SCALE="$1"
      DISK_VOLUME_REQUESTED=1
      shift
      continue
      ;;
    --disk-volume-hdf5)
      need_value "$arg" "$@"
      DISK_VOLUME_HDF5_PATH="$1"
      DISK_VOLUME_REQUESTED=1
      shift
      continue
      ;;
    --disk-volume-out)
      need_value "$arg" "$@"
      DISK_VOLUME_OUT="$1"
      DISK_VOLUME_OUT_EXPLICIT=1
      DISK_VOLUME_REQUESTED=1
      shift
      continue
      ;;
    --disk-volume-nr)
      need_value "$arg" "$@"
      DISK_VOLUME_NR="$1"
      DISK_VOLUME_REQUESTED=1
      shift
      continue
      ;;
    --disk-volume-nphi)
      need_value "$arg" "$@"
      DISK_VOLUME_NPHI="$1"
      DISK_VOLUME_REQUESTED=1
      shift
      continue
      ;;
    --disk-volume-nz)
      need_value "$arg" "$@"
      DISK_VOLUME_NZ="$1"
      DISK_VOLUME_REQUESTED=1
      shift
      continue
      ;;
    --disk-volume-z-max)
      need_value "$arg" "$@"
      DISK_VOLUME_Z_MAX="$1"
      DISK_VOLUME_REQUESTED=1
      shift
      continue
      ;;
    --disk-grmhd-nr)
      need_value "$arg" "$@"
      DISK_GRMHD_NR="$1"
      shift
      continue
      ;;
    --disk-grmhd-nphi)
      need_value "$arg" "$@"
      DISK_GRMHD_NPHI="$1"
      shift
      continue
      ;;
    --disk-grmhd-nz)
      need_value "$arg" "$@"
      DISK_GRMHD_NZ="$1"
      shift
      continue
      ;;
    --disk-grmhd-z-max)
      need_value "$arg" "$@"
      DISK_GRMHD_Z_MAX="$1"
      shift
      continue
      ;;
    --disk-grmhd-r-warp)
      need_value "$arg" "$@"
      DISK_GRMHD_R_WARP="$1"
      shift
      continue
      ;;
    --disk-grmhd-u-to-thetae)
      need_value "$arg" "$@"
      DISK_GRMHD_U_TO_THETAE="$1"
      DISK_GRMHD_U_TO_THETAE_SET=1
      shift
      continue
      ;;
    --disk-grmhd-electron-model)
      need_value "$arg" "$@"
      DISK_GRMHD_ELECTRON_MODEL="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
      DISK_GRMHD_ELECTRON_MODEL_SET=1
      shift
      case "$DISK_GRMHD_ELECTRON_MODEL" in
        auto|single-temp|r-beta|eht-r-beta-v1) ;;
        *)
          echo "error: --disk-grmhd-electron-model must be one of auto, single-temp, r-beta, eht-r-beta-v1" >&2
          exit 2
          ;;
      esac
      continue
      ;;
    --disk-grmhd-electron-r-low)
      need_value "$arg" "$@"
      DISK_GRMHD_ELECTRON_R_LOW="$1"
      DISK_GRMHD_ELECTRON_R_LOW_SET=1
      shift
      continue
      ;;
    --disk-grmhd-electron-r-high)
      need_value "$arg" "$@"
      DISK_GRMHD_ELECTRON_R_HIGH="$1"
      DISK_GRMHD_ELECTRON_R_HIGH_SET=1
      shift
      continue
      ;;
    --disk-grmhd-adiabatic-gamma)
      need_value "$arg" "$@"
      DISK_GRMHD_ADIABATIC_GAMMA="$1"
      DISK_GRMHD_ADIABATIC_GAMMA_SET=1
      shift
      continue
      ;;
    --disk-grmhd-units)
      need_value "$arg" "$@"
      DISK_GRMHD_PHYSICAL_UNITS="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
      shift
      case "$DISK_GRMHD_PHYSICAL_UNITS" in
        auto|calibrated) ;;
        *)
          echo "error: --disk-grmhd-units must be one of auto, calibrated" >&2
          exit 2
          ;;
      esac
      continue
      ;;
    --disk-grmhd-mdot-code)
      need_value "$arg" "$@"
      DISK_GRMHD_MDOT_CODE="$1"
      shift
      continue
      ;;
    --disk-grmhd-mdot-code-provenance)
      need_value "$arg" "$@"
      DISK_GRMHD_MDOT_CODE_PROVENANCE="$1"
      shift
      continue
      ;;
    --disk-grmhd-rho0-g-cm3)
      need_value "$arg" "$@"
      DISK_GRMHD_RHO0_G_CM3="$1"
      shift
      continue
      ;;
    --disk-grmhd-m-unit-g)
      need_value "$arg" "$@"
      DISK_GRMHD_M_UNIT_G="$1"
      shift
      continue
      ;;
    --disk-grmhd-composition)
      need_value "$arg" "$@"
      DISK_GRMHD_COMPOSITION="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
      shift
      case "$DISK_GRMHD_COMPOSITION" in
        auto|fully-ionized-h-he) ;;
        *)
          echo "error: --disk-grmhd-composition must be one of auto, fully-ionized-h-he" >&2
          exit 2
          ;;
      esac
      continue
      ;;
    --disk-grmhd-hydrogen-mass-fraction)
      need_value "$arg" "$@"
      DISK_GRMHD_HYDROGEN_MASS_FRACTION="$1"
      shift
      continue
      ;;
    --disk-grmhd-native-3d)
      need_value "$arg" "$@"
      DISK_GRMHD_NATIVE_3D="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
      shift
      case "$DISK_GRMHD_NATIVE_3D" in
        auto|on|off) ;;
        *)
          echo "error: --disk-grmhd-native-3d must be one of auto, on, off" >&2
          exit 2
          ;;
      esac
      continue
      ;;
    --disk-grmhd-velocity-mode)
      need_value "$arg" "$@"
      DISK_GRMHD_VELOCITY_MODE="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
      shift
      case "$DISK_GRMHD_VELOCITY_MODE" in
        auto|beta|four-velocity) ;;
        *)
          echo "error: --disk-grmhd-velocity-mode must be one of auto, beta, four-velocity" >&2
          exit 2
          ;;
      esac
      continue
      ;;
    --disk-grmhd-phi-contrast)
      need_value "$arg" "$@"
      DISK_GRMHD_PHI_CONTRAST="$1"
      shift
      continue
      ;;
    --disk-grmhd-phi-contrast-max-ratio)
      need_value "$arg" "$@"
      DISK_GRMHD_PHI_CONTRAST_MAX_RATIO="$1"
      shift
      continue
      ;;
    --disk-grmhd-phi-residual-smooth)
      need_value "$arg" "$@"
      DISK_GRMHD_PHI_RESIDUAL_SMOOTH="$1"
      shift
      continue
      ;;
    --disk-grmhd-phi-residual-smooth-passes)
      need_value "$arg" "$@"
      DISK_GRMHD_PHI_RESIDUAL_SMOOTH_PASSES="$1"
      shift
      continue
      ;;
    --disk-grmhd-rz-residual-smooth)
      need_value "$arg" "$@"
      DISK_GRMHD_RZ_RESIDUAL_SMOOTH="$1"
      shift
      continue
      ;;
    --disk-grmhd-rz-residual-smooth-passes)
      need_value "$arg" "$@"
      DISK_GRMHD_RZ_RESIDUAL_SMOOTH_PASSES="$1"
      shift
      continue
      ;;
    --hdf5-u0-key|--disk-hdf5-u0-key)
      need_value "$arg" "$@"
      DISK_HDF5_U0_KEY="$1"
      shift
      continue
      ;;
    --disk-grmhd-debug)
      need_value "$arg" "$@"
      DISK_GRMHD_DEBUG="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
      shift
      continue
      ;;
    --disk-repr)
      need_value "$arg" "$@"
      DISK_REPR_VALUE="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
      DISK_REPR_SET=1
      shift
      continue
      ;;
    --disk-source)
      need_value "$arg" "$@"
      DISK_SOURCE_VALUE="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
      DISK_SOURCE_SET=1
      shift
      continue
      ;;
    --disk-pluto)
      DISK_PLUTO_MODE=1
      continue
      ;;
    --disk-pluto-path)
      need_value "$arg" "$@"
      DISK_PLUTO_MODE=1
      DISK_HDF5_PATH="$1"
      shift
      continue
      ;;
    --disk-hdf5-preset)
      need_value "$arg" "$@"
      DISK_HDF5_PRESET="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
      shift
      continue
      ;;
    --disk-hdf5-atlas-mode)
      need_value "$arg" "$@"
      DISK_HDF5_ATLAS_MODE="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
      shift
      continue
      ;;
    --disk-hdf5-photosphere-h-over-r)
      need_value "$arg" "$@"
      DISK_HDF5_PHOTOSPHERE_H_OVER_R="$1"
      shift
      continue
      ;;
    --disk-hdf5-photosphere-contrast)
      need_value "$arg" "$@"
      DISK_HDF5_PHOTOSPHERE_CONTRAST="$1"
      shift
      continue
      ;;
    --disk-hdf5-photosphere-max-ratio)
      need_value "$arg" "$@"
      DISK_HDF5_PHOTOSPHERE_MAX_RATIO="$1"
      shift
      continue
      ;;
    --disk-hdf5-photosphere-velocity-source)
      need_value "$arg" "$@"
      DISK_HDF5_PHOTOSPHERE_VELOCITY_SOURCE="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
      shift
      continue
      ;;
    --disk-hdf5-photosphere-corona-mix)
      need_value "$arg" "$@"
      DISK_HDF5_PHOTOSPHERE_CORONA_MIX="$1"
      shift
      continue
      ;;
    --disk-hdf5-photosphere-corona-h-over-r)
      need_value "$arg" "$@"
      DISK_HDF5_PHOTOSPHERE_CORONA_H_OVER_R="$1"
      shift
      continue
      ;;
    --disk-hdf5-r-key)
      need_value "$arg" "$@"
      DISK_HDF5_R_KEY="$1"
      shift
      continue
      ;;
    --disk-hdf5-phi-key)
      need_value "$arg" "$@"
      DISK_HDF5_PHI_KEY="$1"
      shift
      continue
      ;;
    --disk-hdf5-rho-key)
      need_value "$arg" "$@"
      DISK_HDF5_RHO_KEY="$1"
      shift
      continue
      ;;
    --disk-hdf5-temp-key)
      need_value "$arg" "$@"
      DISK_HDF5_TEMP_KEY="$1"
      shift
      continue
      ;;
    --disk-hdf5-vr-key)
      need_value "$arg" "$@"
      DISK_HDF5_VR_KEY="$1"
      shift
      continue
      ;;
    --disk-hdf5-vphi-key)
      need_value "$arg" "$@"
      DISK_HDF5_VPHI_KEY="$1"
      shift
      continue
      ;;
    --disk-hdf5-vz-key)
      need_value "$arg" "$@"
      DISK_HDF5_VZ_KEY="$1"
      shift
      continue
      ;;
    --disk-hdf5-br-key)
      need_value "$arg" "$@"
      DISK_HDF5_BR_KEY="$1"
      shift
      continue
      ;;
    --disk-hdf5-bphi-key)
      need_value "$arg" "$@"
      DISK_HDF5_BPHI_KEY="$1"
      shift
      continue
      ;;
    --disk-hdf5-bz-key)
      need_value "$arg" "$@"
      DISK_HDF5_BZ_KEY="$1"
      shift
      continue
      ;;
    --disk-hdf5-theta-key)
      need_value "$arg" "$@"
      DISK_HDF5_THETA_KEY="$1"
      shift
      continue
      ;;
    --disk-hdf5-flow)
      DISK_HDF5_FLOW=1
      continue
      ;;
    --disk-hdf5-sample)
      DISK_HDF5_SAMPLE=1
      continue
      ;;
    --disk-hdf5-sample-out)
      need_value "$arg" "$@"
      DISK_HDF5_SAMPLE_OUT="$1"
      DISK_HDF5_SAMPLE_OUT_EXPLICIT=1
      shift
      continue
      ;;
    --disk-hdf5-sample-nr)
      need_value "$arg" "$@"
      DISK_HDF5_SAMPLE_NR="$1"
      shift
      continue
      ;;
    --disk-hdf5-sample-nth)
      need_value "$arg" "$@"
      DISK_HDF5_SAMPLE_NTH="$1"
      shift
      continue
      ;;
    --disk-hdf5-sample-nphi)
      need_value "$arg" "$@"
      DISK_HDF5_SAMPLE_NPHI="$1"
      shift
      continue
      ;;
    --disk-hdf5-sample-spin)
      need_value "$arg" "$@"
      DISK_HDF5_SAMPLE_SPIN="$1"
      shift
      continue
      ;;
    --disk-hdf5-sample-r-in)
      need_value "$arg" "$@"
      DISK_HDF5_SAMPLE_R_IN="$1"
      shift
      continue
      ;;
    --disk-hdf5-sample-r-max-pressure)
      need_value "$arg" "$@"
      DISK_HDF5_SAMPLE_R_MAX_PRESSURE="$1"
      shift
      continue
      ;;
    --disk-hdf5-sample-n-poly)
      need_value "$arg" "$@"
      DISK_HDF5_SAMPLE_N_POLY="$1"
      shift
      continue
      ;;
    --disk-hdf5-sample-target-beta)
      need_value "$arg" "$@"
      DISK_HDF5_SAMPLE_TARGET_BETA="$1"
      shift
      continue
      ;;
    --disk-hdf5-sample-rho-cut-frac)
      need_value "$arg" "$@"
      DISK_HDF5_SAMPLE_RHO_CUT_FRAC="$1"
      shift
      continue
      ;;
    --disk-hdf5-sample-perturb)
      need_value "$arg" "$@"
      DISK_HDF5_SAMPLE_PERTURB="$1"
      shift
      continue
      ;;
    --disk-hdf5-sample-seed)
      need_value "$arg" "$@"
      DISK_HDF5_SAMPLE_SEED="$1"
      shift
      continue
      ;;
    --disk-hdf5-sample-sigma-max)
      need_value "$arg" "$@"
      DISK_HDF5_SAMPLE_SIGMA_MAX="$1"
      shift
      continue
      ;;
    --disk-ic-seed)
      need_value "$arg" "$@"
      DISK_IC_SEED="$1"
      shift
      continue
      ;;
    --disk-ic-amp)
      need_value "$arg" "$@"
      DISK_IC_AMP="$1"
      shift
      continue
      ;;
    --disk-ic-scale)
      need_value "$arg" "$@"
      DISK_IC_SCALE="$1"
      shift
      continue
      ;;
    --disk-hdf5-out)
      need_value "$arg" "$@"
      DISK_HDF5_OUT="$1"
      DISK_HDF5_OUT_EXPLICIT=1
      shift
      continue
      ;;
    --disk-hdf5-r-to-rs)
      need_value "$arg" "$@"
      DISK_HDF5_R_TO_RS="$1"
      shift
      continue
      ;;
    --disk-hdf5-kepler-gm)
      need_value "$arg" "$@"
      DISK_HDF5_KEPLER_GM="$1"
      shift
      continue
      ;;
    --disk-hdf5-theta-index)
      need_value "$arg" "$@"
      DISK_HDF5_THETA_INDEX="$1"
      shift
      continue
      ;;
    --disk-hdf5-theta-average)
      DISK_HDF5_THETA_AVERAGE=1
      continue
      ;;
    --disk-hdf5-density-log)
      DISK_HDF5_DENSITY_LOG=1
      continue
      ;;
    --disk-hdf5-temp-is-scale)
      DISK_HDF5_TEMP_IS_SCALE=1
      continue
      ;;
    --disk-hdf5-vr-is-ratio)
      DISK_HDF5_VR_IS_RATIO=1
      continue
      ;;
    --disk-hdf5-vphi-is-scale)
      DISK_HDF5_VPHI_IS_SCALE=1
      continue
      ;;
    --disk-hdf5-density-p-lo)
      need_value "$arg" "$@"
      DISK_HDF5_DENSITY_P_LO="$1"
      shift
      continue
      ;;
    --disk-hdf5-density-p-hi)
      need_value "$arg" "$@"
      DISK_HDF5_DENSITY_P_HI="$1"
      shift
      continue
      ;;
    --mode)
      need_value "$arg" "$@"
      MODE="$1"
      shift
      case "$MODE" in
        debug)
          COLLISIONS_MODE="debug"
          echo "warn: --mode debug is deprecated; use --debug." >&2
          ;;
        fast)
          COLLISIONS_MODE="auto"
          echo "warn: --mode fast is deprecated and now has no effect; GPU runtime is the default." >&2
          ;;
        *)
          echo "error: --mode must be one of debug, fast" >&2
          exit 2
          ;;
      esac
      continue
      ;;
    --collisions)
      need_value "$arg" "$@"
      mode_value="$1"
      shift
      case "$mode_value" in
        debug)
          COLLISIONS_MODE="debug"
          MODE="debug"
          echo "warn: --collisions debug is deprecated; use --debug." >&2
          ;;
        auto)
          COLLISIONS_MODE="auto"
          MODE="fast"
          echo "warn: --collisions auto is deprecated and ignored; the runtime now manages intermediates automatically." >&2
          ;;
        linear32)
          COLLISIONS_MODE="auto"
          MODE="fast"
          HDR_INTERMEDIATE_REQUESTED=1
          echo "warn: --collisions linear32 is deprecated; using --hdr-intermediate." >&2
          ;;
        hdr)
          COLLISIONS_MODE="auto"
          MODE="fast"
          HDR_INTERMEDIATE_REQUESTED=1
          echo "warn: --collisions hdr is deprecated; using --hdr-intermediate." >&2
          ;;
        none)
          COLLISIONS_MODE="auto"
          MODE="fast"
          echo "warn: --collisions none is deprecated and ignored; the runtime now manages temporary intermediates automatically." >&2
          ;;
        keep)
          # Backward compatibility alias
          COLLISIONS_MODE="debug"
          MODE="debug"
          echo "warn: --collisions keep is deprecated; use --debug." >&2
          ;;
        temp)
          # Backward compatibility alias
          COLLISIONS_MODE="auto"
          MODE="fast"
          echo "warn: --collisions temp is deprecated and ignored; the runtime now manages temporary intermediates automatically." >&2
          ;;
        *)
          echo "error: --collisions must be one of debug, auto, linear32, hdr, none" >&2
          exit 2
          ;;
      esac
      continue
      ;;
    --hdr-intermediate|--linear32-intermediate)
      HDR_INTERMEDIATE_REQUESTED=1
      continue
      ;;
    --taa-samples)
      need_value "$arg" "$@"
      val="$1"
      shift
      if ! [[ "$val" =~ ^[0-9]+$ ]] || [[ "$val" -lt 1 ]]; then
        echo "error: --taa-samples must be a positive integer (1 = off)" >&2
        exit 2
      fi
      # Temporal AA averages linear HDR across jittered passes, so it needs the
      # HDR intermediate compose path. Force it on for N>1.
      if [[ "$val" -gt 1 ]]; then
        HDR_INTERMEDIATE_REQUESTED=1
      fi
      SWIFT_ARGS+=("$arg" "$val")
      ;;
    --temp-collisions)
      echo "warn: --temp-collisions is deprecated and ignored; the runtime now manages temporary intermediates automatically." >&2
      continue
      ;;
    --keep-collisions)
      COLLISIONS_MODE="debug"
      MODE="debug"
      echo "warn: --keep-collisions is deprecated; use --debug." >&2
      continue
      ;;
    --compose)
      need_value "$arg" "$@"
      LEGACY_COMPOSE_OVERRIDE="$1"
      shift
      case "$LEGACY_COMPOSE_OVERRIDE" in
        gpu|python)
          echo "warn: --compose is deprecated and ignored; GPU compose is always used." >&2
          ;;
        *)
          echo "error: --compose must be one of gpu, python" >&2
          exit 2
          ;;
      esac
      continue
      ;;
    --cpu-mixed)
      PIPELINE_MODE="gpu-only"
      PIPELINE_ARG_PRESENT=1
      echo "warn: --cpu-mixed is deprecated and ignored; GPU runtime is always used." >&2
      continue
      ;;
    --gpu-only)
      PIPELINE_MODE="gpu-only"
      PIPELINE_ARG_PRESENT=1
      continue
      ;;
    --pipeline)
      need_value "$arg" "$@"
      pipeline_mode="$1"
      shift
      PIPELINE_ARG_PRESENT=1
      case "$pipeline_mode" in
        cpu-mixed)
          PIPELINE_MODE="gpu-only"
          echo "warn: --pipeline cpu-mixed is deprecated and ignored; GPU runtime is always used." >&2
          ;;
        gpu-only)
          PIPELINE_MODE="gpu-only"
          ;;
        *)
          echo "error: --pipeline must be one of cpu-mixed, gpu-only" >&2
          exit 2
          ;;
      esac
      continue
      ;;
    --match-cpu)
      # Kept for backward compatibility: silently preserve GPU runtime.
      PIPELINE_MODE="gpu-only"
      PIPELINE_ARG_PRESENT=1
      echo "warn: --match-cpu is deprecated and ignored; GPU runtime is always used." >&2
      continue
      ;;
    --gpu-native)
      # Kept for backward compatibility: silently preserve GPU runtime.
      PIPELINE_MODE="gpu-only"
      PIPELINE_ARG_PRESENT=1
      echo "warn: --gpu-native is deprecated and ignored; GPU runtime is always used." >&2
      continue
      ;;
    --gpu-pure)
      # Kept for backward compatibility: map to gpu-only terminology.
      PIPELINE_MODE="gpu-only"
      PIPELINE_ARG_PRESENT=1
      continue
      ;;
    --gpu-hybrid)
      # Kept for backward compatibility: silently preserve GPU runtime.
      PIPELINE_MODE="gpu-only"
      PIPELINE_ARG_PRESENT=1
      echo "warn: --gpu-hybrid is deprecated and ignored; GPU runtime is always used." >&2
      continue
      ;;
    --fast)
      MODE="fast"
      COLLISIONS_MODE="auto"
      echo "warn: --fast is deprecated and ignored; GPU runtime is the default." >&2
      continue
      ;;
    --debug)
      MODE="debug"
      COLLISIONS_MODE="debug"
      continue
      ;;
    --ssaa)
      need_value "$arg" "$@"
      SSAA="$1"
      shift
      SSAA_EXPLICIT=1
      case "$SSAA" in
        1|2|4) ;;
        *)
          echo "error: --ssaa must be one of 1, 2, 4" >&2
          exit 2
          ;;
      esac
      continue
      ;;
    --sample)
      echo "error: --sample has been removed. Use --ssaa (1, 2, 4)." >&2
      exit 2
      ;;
    --width)
      need_value "$arg" "$@"
      WIDTH_VALUE="$1"
      WIDTH_SET=1
      shift
      continue
      ;;
    --height)
      need_value "$arg" "$@"
      HEIGHT_VALUE="$1"
      HEIGHT_SET=1
      shift
      continue
      ;;
    --tile-size)
      need_value "$arg" "$@"
      TILE_SIZE_VALUE="$1"
      TILE_SIZE_EXPLICIT=1
      shift
      continue
      ;;
    --trace-hdr-direct|--trace-linear-hdr)
      need_value "$arg" "$@"
      val="$1"
      shift
      case "$val" in
        auto|on|off) ;;
        *)
          echo "error: $arg must be one of auto, on, off" >&2
          exit 2
          ;;
      esac
      SWIFT_ARGS+=("$arg" "$val")
      continue
      ;;
  esac

  if [[ "$PY_MODE" -eq 1 ]]; then
    PY_ARGS+=("$arg")
    continue
  fi

  case "$arg" in
    --rcp)
      need_value "$arg" "$@"
      val="$1"
      shift
      SWIFT_ARGS+=("$arg" "$val")
      PY_ARGS+=("$arg" "$val")
      ;;
    --metric)
      need_value "$arg" "$@"
      val="$1"
      shift
      METRIC_VALUE="$val"
      METRIC_EXPLICIT=1
      SWIFT_ARGS+=("$arg" "$val")
      ;;
    --geodesic-integrator)
      need_value "$arg" "$@"
      val="$1"
      shift
      case "$val" in
        legacy|default|bl|boyer-lindquist|cartesian-ks-candidate|ks-candidate) ;;
        *)
          echo "error: --geodesic-integrator must be legacy or cartesian-ks-candidate" >&2
          exit 2
          ;;
      esac
      SWIFT_ARGS+=("$arg" "$val")
      ;;
    --kerr-chart)
      need_value "$arg" "$@"
      val="$1"
      shift
      case "$val" in
        auto|bl|boyer-lindquist|legacy|ks|kerr-schild|cartesian-ks) ;;
        *)
          echo "error: --kerr-chart must be auto, bl or ks" >&2
          exit 2
          ;;
      esac
      SWIFT_ARGS+=("$arg" "$val")
      ;;
    --disk-model)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_MODEL_VALUE="$(printf '%s' "$val" | tr '[:upper:]' '[:lower:]')"
      DISK_MODEL_SET=1
      SWIFT_ARGS+=("$arg" "$val")
      ;;
    --disk-physics-mode)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_PHYSICS_MODE_VALUE="$(canonical_disk_mode "$val")"
      case "$DISK_PHYSICS_MODE_VALUE" in
        thin|thick|precision|grmhd) ;;
        *)
          echo "error: --disk-physics-mode must be one of thin, thick, precision, grmhd, auto" >&2
          exit 2
          ;;
      esac
      DISK_MODE_ARG_PRESENT=1
      SWIFT_ARGS+=("$arg" "$DISK_PHYSICS_MODE_VALUE")
      ;;
    --disk-physics)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_PHYSICS_PROFILE_VALUE="$(printf '%s' "$val" | tr '[:upper:]' '[:lower:]')"
      DISK_PHYSICS_MODE_VALUE="$(canonical_disk_physics_mode "$DISK_PHYSICS_PROFILE_VALUE")"
      case "$DISK_PHYSICS_MODE_VALUE" in
        thin|thick|precision|grmhd) ;;
        *)
          echo "error: --disk-physics must be one of legacy, thin, thick, eht (legacy aliases: precision, grmhd)" >&2
          exit 2
          ;;
      esac
      DISK_MODE_ARG_PRESENT=1
      SWIFT_ARGS+=("$arg" "$DISK_PHYSICS_PROFILE_VALUE")
      ;;
    --disk-mode)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_PHYSICS_MODE_VALUE="$(canonical_disk_mode "$val")"
      case "$DISK_PHYSICS_MODE_VALUE" in
        thin|thick|precision|grmhd) ;;
        *)
          echo "error: --disk-mode must be one of thin, thick, precision, grmhd, auto" >&2
          exit 2
          ;;
      esac
      DISK_MODE_ARG_PRESENT=1
      SWIFT_ARGS+=("$arg" "$DISK_PHYSICS_MODE_VALUE")
      ;;
    --disk-atlas)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_ATLAS_VALUE="$val"
      DISK_ATLAS_SET=1
      SWIFT_ARGS+=("$arg" "$val")
      ;;
    --disk-atlas-stack)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_ATLAS_STACK_VALUE="$val"
      SWIFT_ARGS+=("$arg" "$val")
      ;;
    --disk-atlas-width)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_ATLAS_WIDTH_VALUE="$val"
      SWIFT_ARGS+=("$arg" "$val")
      ;;
    --disk-atlas-height)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_ATLAS_HEIGHT_VALUE="$val"
      SWIFT_ARGS+=("$arg" "$val")
      ;;
    --disk-atlas-r-min)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_ATLAS_R_MIN_VALUE="$val"
      SWIFT_ARGS+=("$arg" "$val")
      ;;
    --disk-atlas-r-max)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_ATLAS_R_MAX_VALUE="$val"
      SWIFT_ARGS+=("$arg" "$val")
      ;;
    --disk-atlas-r-warp)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_ATLAS_R_WARP_VALUE="$val"
      SWIFT_ARGS+=("$arg" "$val")
      ;;
    --disk-orbital-boost)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_ORBITAL_BOOST_SET=1
      SWIFT_ARGS+=("$arg" "$val")
      PY_ARGS+=("$arg" "$val")
      ;;
    --disk-orbital-boost-inner)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_ORBITAL_BOOST_INNER_SET=1
      SWIFT_ARGS+=("$arg" "$val")
      PY_ARGS+=("$arg" "$val")
      ;;
    --disk-orbital-boost-outer)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_ORBITAL_BOOST_OUTER_SET=1
      SWIFT_ARGS+=("$arg" "$val")
      PY_ARGS+=("$arg" "$val")
      ;;
    --disk-radial-drift)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_RADIAL_DRIFT_SET=1
      SWIFT_ARGS+=("$arg" "$val")
      PY_ARGS+=("$arg" "$val")
      ;;
    --disk-radial-drift-inner)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_RADIAL_DRIFT_INNER_SET=1
      SWIFT_ARGS+=("$arg" "$val")
      PY_ARGS+=("$arg" "$val")
      ;;
    --disk-radial-drift-outer)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_RADIAL_DRIFT_OUTER_SET=1
      SWIFT_ARGS+=("$arg" "$val")
      PY_ARGS+=("$arg" "$val")
      ;;
    --disk-turbulence)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_TURBULENCE_SET=1
      SWIFT_ARGS+=("$arg" "$val")
      PY_ARGS+=("$arg" "$val")
      ;;
    --disk-turbulence-inner)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_TURBULENCE_INNER_SET=1
      SWIFT_ARGS+=("$arg" "$val")
      PY_ARGS+=("$arg" "$val")
      ;;
    --disk-turbulence-outer)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_TURBULENCE_OUTER_SET=1
      SWIFT_ARGS+=("$arg" "$val")
      PY_ARGS+=("$arg" "$val")
      ;;
    --disk-flow-step)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_FLOW_STEP_SET=1
      SWIFT_ARGS+=("$arg" "$val")
      PY_ARGS+=("$arg" "$val")
      ;;
    --disk-flow-steps)
      need_value "$arg" "$@"
      val="$1"
      shift
      DISK_FLOW_STEPS_SET=1
      SWIFT_ARGS+=("$arg" "$val")
      PY_ARGS+=("$arg" "$val")
      ;;
    --maxSteps|--max-steps)
      need_value "$arg" "$@"
      val="$1"
      shift
      MAX_STEPS_VALUE="$val"
      SWIFT_ARGS+=(--maxSteps "$val")
      ;;
    --kerr-substeps)
      need_value "$arg" "$@"
      val="$1"
      shift
      KERR_SUBSTEPS_VALUE="$val"
      SWIFT_ARGS+=("$arg" "$val")
      ;;
    --preset)
      need_value "$arg" "$@"
      val="$1"
      shift
      PRESET_VALUE="$val"
      SWIFT_ARGS+=("$arg" "$val")
      ;;
    --kerr-legacy)
      echo "error: --kerr-legacy has been removed. Kerr now uses a single 3D Hamiltonian path." >&2
      exit 2
      ;;
    --kerr-use-u)
      echo "error: --kerr-use-u has been removed after validation tests showed no practical gain." >&2
      exit 2
      ;;
	    --presentation-mode|--presentation)
      need_value "$arg" "$@"
      PRESENTATION_MODE_VALUE="$1"
      PRESENTATION_MODE_EXPLICIT=1
      shift
      ;;
    --bh-mass)
      need_value "$arg" "$@"
      val="$1"
      shift
      if ! awk -v x="$val" 'BEGIN { exit !(x >= 1.0e20) }'; then
        echo "error: --bh-mass must be finite and >= 1e20 kg (the renderer's authoritative supported range)." >&2
        exit 2
      fi
      GRMHD_BLACK_HOLE_MASS_KG="$val"
      SWIFT_ARGS+=("$arg" "$val")
      ;;
    --mdot)
      need_value "$arg" "$@"
      val="$1"
      shift
      GRMHD_TARGET_MDOT_KG_S="$val"
      SWIFT_ARGS+=("$arg" "$val")
      ;;
    --mdot-edd)
      need_value "$arg" "$@"
      val="$1"
      shift
      GRMHD_TARGET_MDOT_EDD="$val"
      SWIFT_ARGS+=("$arg" "$val")
      ;;
    --eta)
      need_value "$arg" "$@"
      val="$1"
      shift
      GRMHD_EDDINGTON_EFFICIENCY="$val"
      SWIFT_ARGS+=("$arg" "$val")
      ;;
    --observer-start-proper-seconds|--observer-shutter-proper-seconds|--observer-row-delay-proper-seconds)
      need_value "$arg" "$@"
      val="$1"
      shift
      SWIFT_ARGS+=("$arg" "$val")
      ;;
    --camX|--camY|--camZ|--fov|--roll|--observer-frame|--observer-boost-base|--observer-beta-r|--observer-beta-theta|--observer-beta-phi|--observer-worldline|--observer-shutter|--observer-proper-time-seconds|--observer-shutter-seconds|--observer-shutter-samples|--observer-rolling-row-delay-seconds|--observer-source-timing|--observer-worldline-omega|--observer-transport-step-m|--observer-worldline-readback|--observer-worldline-radiance-out|--diskH|--h|--spin|--kerr-tol|--kerr-escape-mult|--kerr-radial-scale|--kerr-azimuth-scale|--kerr-impact-scale|--disk-time|--disk-orbital-boost|--disk-radial-drift|--disk-turbulence|--disk-orbital-boost-inner|--disk-orbital-boost-outer|--disk-radial-drift-inner|--disk-radial-drift-outer|--disk-turbulence-inner|--disk-turbulence-outer|--disk-flow-step|--disk-flow-steps|--disk-mdot-edd|--disk-radiative-efficiency|--disk-mode|--disk-physics-mode|--disk-plunge-floor|--disk-thick-scale|--disk-color-factor|--disk-returning-rad|--disk-return-bounces|--disk-rt-steps|--disk-scattering-albedo|--disk-precision-texture|--disk-precision-clouds|--disk-cloud-coverage|--disk-cloud-optical-depth|--disk-cloud-porosity|--disk-cloud-aspect|--disk-volume-ks-v1|--thin-limb-law|--disk-cloud-shadow-strength|--disk-model|--disk-atlas|--disk-atlas-width|--disk-atlas-height|--disk-atlas-temp-scale|--disk-atlas-density-blend|--disk-atlas-vr-scale|--disk-atlas-vphi-scale|--disk-atlas-vphi-scale|--disk-atlas-r-min|--disk-atlas-r-max|--disk-atlas-r-warp|--disk-grmhd-density-scale|--disk-grmhd-b-scale|--disk-grmhd-emission-scale|--disk-grmhd-absorption-scale|--disk-grmhd-vel-scale|--grmhd-covariant-transfer|--disk-polarized-rt|--disk-pol-frac|--disk-faraday-rot|--disk-faraday-conv|--visible-mode|--visible-emission-model|--visible-synch-alpha|--visible-synch-scale|--visible-kappa|--grmhd-branch-isolation|--grmhd-transport-alpha-scale|--grmhd-smooth-weight|--grmhd-smooth-emission-scale|--grmhd-cloud-emission-scale|--pcd-density-exp|--pcd-emissivity-scale|--pcd-opacity-scale|--pcd-seed|--pcd-structure-scale|--pcd-spiral-amp|--pcd-spiral-pitch|--pcd-clump-contrast|--pcd-hot-crescent|--disk-spectral-volume|--thin-photosphere|--thin-h-over-r-base|--thin-h-over-r-inner|--thin-h-over-r-outer|--thin-radial-taper|--thin-weight-power-emission|--thin-weight-power-absorption|--corona-layer|--corona-h-over-r|--corona-weight-power|--thermal-transfer-mode|--teff-model|--teff-T0|--teff-r0|--teff-p|--bh-mass|--mdot|--r-in|--photosphere-rho-threshold|--disk-cool-absorption|--disk-cool-dust-to-gas|--disk-cool-dust-kappa-v|--disk-cool-dust-beta|--disk-cool-dust-tsub|--disk-cool-dust-twidth|--disk-cool-gas-kappa0|--disk-cool-gas-nu-slope|--disk-cool-clump-strength|--ray-bundle|--ray-bundle-jacobian|--ray-bundle-jacobian-strength|--ray-bundle-footprint-clamp|--exposure-mode|--exposure-ev|--compose-precision|--camera-model|--camera-profile|--camera-profile-json|--realism-profile|--camera-psf-sigma|--camera-read-noise|--camera-shot-noise|--camera-flare|--camera-bloom|--camera-bloom-radius|--camera-f-number|--camera-iso|--camera-shutter|--photographic-calibration|--camera-luminance-scale|--motion-blur-samples|--motion-blur-time-lapse|--eye-photometric|--eye-nd|--eye-adaptation|--eye-target-luminance|--eye-white-multiple|--camera-photon-noise|--camera-photon-scale|--camera-diffraction|--camera-focus-depth|--camera-dof-strength|--camera-aperture-blades|--camera-aperture-rotation|--background|--bg-stars|--bg-star-density|--bg-star-strength|--bg-nebula-strength|--sky-catalog|--sky-catalog-gain|--ssaa-integrate|--trace-inflight|--mdot-edd|--eta|--fcol|--thick-scale|--cloud-tau|--nu-obs-hz|--rt-steps|--visible-policy|--realism-debug|--compose-hdr-in|--compose-linear32-in)
      need_value "$arg" "$@"
      val="$1"
      shift
      SWIFT_ARGS+=("$arg" "$val")
      ;;
    --spectral-step)
      need_value "$arg" "$@"
      val="$1"
      shift
      SPECTRAL_STEP_VALUE="$val"
      SWIFT_ARGS+=("$arg" "$val")
      PY_ARGS+=("$arg" "$val")
      ;;
    --chunk)
      need_value "$arg" "$@"
      val="$1"
      shift
      SWIFT_ARGS+=("$arg" "$val")
      PY_ARGS+=("$arg" "$val")
      ;;
    --exposure-samples)
      need_value "$arg" "$@"
      val="$1"
      shift
      SWIFT_ARGS+=("$arg" "$val")
      PY_ARGS+=("$arg" "$val")
      ;;
    --exposure)
      need_value "$arg" "$@"
      val="$1"
      shift
      EXPOSURE_VALUE="$val"
      SWIFT_ARGS+=("$arg" "$val")
      PY_ARGS+=("$arg" "$val")
      ;;
    --dither|--inner-edge-mult)
      need_value "$arg" "$@"
      val="$1"
      shift
      SWIFT_ARGS+=("$arg" "$val")
      PY_ARGS+=("$arg" "$val")
      ;;
    --look)
      need_value "$arg" "$@"
      val="$1"
      shift
      LOOK_USER_SET=1
      LOOK_SET=1
      LOOK_VALUE="$val"
      SWIFT_ARGS+=("$arg" "$val")
      PY_ARGS+=("$arg" "$val")
      ;;
    *)
      SWIFT_ARGS+=("$arg")
      ;;
  esac
done

# Certification is a signed, scoped admission decision, not a presentation
# alias.  Validate the complete raw request before source defaults, HDF5
# preparation, build selection, or output-directory creation can mutate state.
validate_science_certification_request

if [[ "$DISK_REPR_SET" -eq 1 ]]; then
  case "$DISK_REPR_VALUE" in
    2d|3d) ;;
    *)
      echo "error: --disk-repr must be one of 2d, 3d" >&2
      exit 2
      ;;
  esac
fi

if [[ "$DISK_SOURCE_SET" -eq 1 ]]; then
  case "$DISK_SOURCE_VALUE" in
    flow|perlin|legacy-feb24|legacy-raw|legacy-raw-perlin|raw-perlin|feb24|legacy-582|legacy-ea08066|legacy-f552|perlin-classic|perlin-f552|flow-f552|cloud-f552|procedural-f552|f552|legacy-periodic-thin|periodic-thin|legacy-936|legacy-cinema-thin|perlin-ec7|legacy-ec7|ec7|atlas|hdf5|pluto) ;;
    *)
      echo "error: --disk-source must be one of flow, perlin, legacy-feb24, legacy-f552, legacy-periodic-thin, perlin-classic, perlin-ec7, atlas, hdf5, pluto" >&2
      exit 2
      ;;
  esac
fi

if [[ -n "$DISK_GRMHD_DEBUG" ]]; then
  if [[ "$DISK_GRMHD_DEBUG" != "invariant-dense-count" &&
        "$DISK_GRMHD_DEBUG" != "invariant-dense-correction" &&
        "$DISK_GRMHD_DEBUG" != "invariant-separated-count" &&
        "$DISK_GRMHD_DEBUG" != "invariant-separated-correction" &&
        "$DISK_GRMHD_DEBUG" != "carter-dense-count" &&
        "$DISK_GRMHD_DEBUG" != "carter-dense-correction" ]]; then
    case "$DISK_GRMHD_DEBUG" in
    off|none|rho|b2|j|jnu|i|inu|intensity|teff|t|g|gfactor|y|luma|luminance|peak|lambda_peak|pol|polarization|polfrac|thetae|electron-temperature|te|sigma|magnetization|magnetization-proxy|beta-inv|betainv|inverse-beta|plasma-beta-inv|speed|fluid-speed|beta-mag|gamma|lorentz|lorentz-factor|tau|optical-depth|optical_depth|physics-optical-depth|physics_optical_depth|alpha|absorption|opacity|samples|sample-count|hit-count|active-steps|invalid|nan|nan-inf|invalid-mask|coefficient-domain-excluded|coefficient-excluded|magnetization-excluded|sigma-excluded|beaming|doppler|g3|g-cubed|raw-radiance|raw_radiance|raw-luminance|raw-log|raw-radiance-detail|raw_detail|raw-radiance-narrow|radiance-detail|visible-radiance-detail|source-detail|source_narrow|source-function-detail|j-over-alpha-detail|emissivity-detail|emissivity_narrow|emissivity-pre-transfer-detail|jthermal-weighted-detail|radiance-post-transfer-detail|post-transfer-radiance-detail|ithermal-detail|log-raw|log-intensity|log-inu|post-exposure|exposed|post-tonemap|tone|tonemap|source|source-function|snu|j-over-alpha|tau1|tau-one|tau1-r|photosphere-r|tau-one-radius|tau1-depth|tau-one-depth|tau1-path|photosphere-depth|tau-wide|optical-depth-wide|optical_depth_wide|physics-optical-depth-wide|physics_optical_depth_wide|alpha-wide|opacity-wide|absorption-wide|emission-radius|emission-r|weighted-radius|emission-weighted-radius|r-emission|bmag|b-magnitude|magnetic-field|magnetic-field-strength|epsabs|eps-abs|epsilon-abs|thermalization|abase|a-base|alpha-base|base-opacity|acool|a-cool|alpha-cool|cool-opacity|jthermal|j-thermal|thermal-emissivity|jthin|j-thin|jsynch|j-synch|thin-emissivity|synch-emissivity|source-thermal|thermal-source|s-thermal|source-thin|thin-source|source-synch|synch-source|s-thin|branch-ratio|branch|thin-ratio|thin-fraction|kappa-ratio|kappa-fraction|thin-weight|thin-photosphere-weight|w-thin|jthermal-weighted|j-thermal-weighted|thermal-emissivity-weighted|jthermal-post|emissivity-pre-transfer|pre-transfer-emissivity|pre_transfer_emissivity|thermal-alpha-pre|thermal-tau-pre|alpha-thermal-pre|tau-thermal-pre|thermal-alpha-post|thermal-tau-post|alpha-thermal-post|tau-thermal-post|corona-weight|corona-layer-weight|w-corona|jthermal-cloud|j-thermal-cloud|thermal-cloud-emissivity|jcloud|j-cloud|thermal-cloud-ratio|cloud-ratio|thermal-cloud-fraction|cloud-fraction|i-thermal|ithermal|thermal-contribution|thermal-intensity|radiance-post-transfer|post-transfer-radiance|post_transfer_radiance|i-thermal-cloud|ithermal-cloud|cloud-contribution|cloud-intensity|i-thermal-body|ithermal-body|body-contribution|body-intensity|i-thermal-corona|ithermal-corona|corona-contribution|corona-intensity|emission-layer|emission-height|layer|body-layer-gate|smooth-body-gate|layer-gate|body-proxy|body-source-proxy|photosphere-proxy|hit-mask|hitmask|hit|hits|transfer-saturation|transfer_saturation|tau-saturation|tau_saturation|saturation-from-tau|body-ratio|body_fraction|body-fraction|thermal-body-ratio|photosphere-fraction|skin-body-balance|cloud-body-balance|skin-to-body|cloud-to-body|path|path-length|ray-path|time-delay|ct|impact|impact-parameter|b-impact|ray-impact|flow-residual|residual|phi-residual|data-residual|texture-residual) ;;
    *)
      echo "error: --disk-grmhd-debug must be one of off, rho, b2, jnu, inu, teff, g, y, peak, pol, thetae, sigma, beta-inv, speed, gamma, tau, optical_depth, alpha, samples, invalid, coefficient-domain-excluded, magnetization-excluded, beaming, raw-radiance, raw-log, raw-radiance-detail, source-detail, emissivity-detail, radiance-post-transfer-detail, post-exposure, post-tonemap, source, tau1-r, tau1-depth, tau-wide, optical_depth_wide, alpha-wide, emission-radius, bmag, epsabs, abase, acool, jthermal, jthin, source-thermal, source-thin, branch-ratio, thin-weight, jthermal-weighted, emissivity-pre-transfer, thermal-alpha-pre, thermal-alpha-post, corona-weight, jthermal-cloud, thermal-cloud-ratio, ithermal, radiance-post-transfer, ithermal-cloud, ithermal-body, ithermal-corona, emission-layer, body-layer-gate, body-proxy, hit-mask, transfer-saturation, body-ratio, skin-body-balance, path, impact, flow-residual" >&2
      exit 2
      ;;
    esac
  fi
  case "$DISK_GRMHD_DEBUG" in
    none) DISK_GRMHD_DEBUG="off" ;;
    j) DISK_GRMHD_DEBUG="jnu" ;;
    i|intensity) DISK_GRMHD_DEBUG="inu" ;;
    t) DISK_GRMHD_DEBUG="teff" ;;
    gfactor) DISK_GRMHD_DEBUG="g" ;;
    luma|luminance) DISK_GRMHD_DEBUG="y" ;;
    lambda_peak) DISK_GRMHD_DEBUG="peak" ;;
    polarization|polfrac) DISK_GRMHD_DEBUG="pol" ;;
    electron-temperature|te) DISK_GRMHD_DEBUG="thetae" ;;
    magnetization|magnetization-proxy) DISK_GRMHD_DEBUG="sigma" ;;
    betainv|inverse-beta|plasma-beta-inv) DISK_GRMHD_DEBUG="beta-inv" ;;
    fluid-speed|beta-mag) DISK_GRMHD_DEBUG="speed" ;;
    lorentz|lorentz-factor) DISK_GRMHD_DEBUG="gamma" ;;
    optical-depth|optical_depth|physics-optical-depth|physics_optical_depth) DISK_GRMHD_DEBUG="tau" ;;
    absorption|opacity) DISK_GRMHD_DEBUG="alpha" ;;
    sample-count|hit-count|active-steps) DISK_GRMHD_DEBUG="samples" ;;
    nan|nan-inf|invalid-mask) DISK_GRMHD_DEBUG="invalid" ;;
    invariant-separated-count|carter-dense-count) DISK_GRMHD_DEBUG="invariant-dense-count" ;;
    invariant-separated-correction|carter-dense-correction) DISK_GRMHD_DEBUG="invariant-dense-correction" ;;
    coefficient-excluded) DISK_GRMHD_DEBUG="coefficient-domain-excluded" ;;
    sigma-excluded) DISK_GRMHD_DEBUG="magnetization-excluded" ;;
    doppler|g3|g-cubed) DISK_GRMHD_DEBUG="beaming" ;;
    raw-radiance|raw_radiance|raw-luminance|log-raw|log-intensity|log-inu) DISK_GRMHD_DEBUG="raw-log" ;;
    raw-radiance-detail|raw_detail|raw-radiance-narrow|radiance-detail|visible-radiance-detail) DISK_GRMHD_DEBUG="raw-radiance-detail" ;;
    source_narrow|source-function-detail|j-over-alpha-detail) DISK_GRMHD_DEBUG="source-detail" ;;
    emissivity_narrow|emissivity-pre-transfer-detail|jthermal-weighted-detail) DISK_GRMHD_DEBUG="emissivity-detail" ;;
    post-transfer-radiance-detail|ithermal-detail) DISK_GRMHD_DEBUG="radiance-post-transfer-detail" ;;
    exposed) DISK_GRMHD_DEBUG="post-exposure" ;;
    tone|tonemap) DISK_GRMHD_DEBUG="post-tonemap" ;;
    source-function|snu|j-over-alpha) DISK_GRMHD_DEBUG="source" ;;
    tau1|tau-one|photosphere-r|tau-one-radius) DISK_GRMHD_DEBUG="tau1-r" ;;
    tau-one-depth|tau1-path|photosphere-depth) DISK_GRMHD_DEBUG="tau1-depth" ;;
    optical-depth-wide|optical_depth_wide|physics-optical-depth-wide|physics_optical_depth_wide) DISK_GRMHD_DEBUG="tau-wide" ;;
    opacity-wide|absorption-wide) DISK_GRMHD_DEBUG="alpha-wide" ;;
    emission-r|weighted-radius|emission-weighted-radius|r-emission) DISK_GRMHD_DEBUG="emission-radius" ;;
    b-magnitude|magnetic-field|magnetic-field-strength) DISK_GRMHD_DEBUG="bmag" ;;
    eps-abs|epsilon-abs|thermalization) DISK_GRMHD_DEBUG="epsabs" ;;
    a-base|alpha-base|base-opacity) DISK_GRMHD_DEBUG="abase" ;;
    a-cool|alpha-cool|cool-opacity) DISK_GRMHD_DEBUG="acool" ;;
    j-thermal|thermal-emissivity) DISK_GRMHD_DEBUG="jthermal" ;;
    j-thin|jsynch|j-synch|thin-emissivity|synch-emissivity) DISK_GRMHD_DEBUG="jthin" ;;
    thermal-source|s-thermal) DISK_GRMHD_DEBUG="source-thermal" ;;
    thin-source|source-synch|synch-source|s-thin) DISK_GRMHD_DEBUG="source-thin" ;;
    branch|thin-ratio|thin-fraction|kappa-ratio|kappa-fraction) DISK_GRMHD_DEBUG="branch-ratio" ;;
    thin-photosphere-weight|w-thin) DISK_GRMHD_DEBUG="thin-weight" ;;
    j-thermal-weighted|thermal-emissivity-weighted|jthermal-post|emissivity-pre-transfer|pre-transfer-emissivity|pre_transfer_emissivity) DISK_GRMHD_DEBUG="jthermal-weighted" ;;
    thermal-tau-pre|alpha-thermal-pre|tau-thermal-pre) DISK_GRMHD_DEBUG="thermal-alpha-pre" ;;
	    thermal-tau-post|alpha-thermal-post|tau-thermal-post) DISK_GRMHD_DEBUG="thermal-alpha-post" ;;
	    j-thermal-cloud|thermal-cloud-emissivity|jcloud|j-cloud) DISK_GRMHD_DEBUG="jthermal-cloud" ;;
	    cloud-ratio|thermal-cloud-fraction|cloud-fraction) DISK_GRMHD_DEBUG="thermal-cloud-ratio" ;;
        i-thermal|thermal-contribution|thermal-intensity|radiance-post-transfer|post-transfer-radiance|post_transfer_radiance) DISK_GRMHD_DEBUG="ithermal" ;;
        i-thermal-cloud|cloud-contribution|cloud-intensity) DISK_GRMHD_DEBUG="ithermal-cloud" ;;
        i-thermal-body|ithermal-body|body-contribution|body-intensity) DISK_GRMHD_DEBUG="ithermal-body" ;;
        i-thermal-corona|ithermal-corona|corona-contribution|corona-intensity) DISK_GRMHD_DEBUG="ithermal-corona" ;;
        emission-height|layer) DISK_GRMHD_DEBUG="emission-layer" ;;
        smooth-body-gate|layer-gate) DISK_GRMHD_DEBUG="body-layer-gate" ;;
        body-proxy|body-source-proxy|photosphere-proxy) DISK_GRMHD_DEBUG="body-proxy" ;;
        hitmask|hit|hits) DISK_GRMHD_DEBUG="hit-mask" ;;
        transfer_saturation|tau-saturation|tau_saturation|saturation-from-tau) DISK_GRMHD_DEBUG="transfer-saturation" ;;
        body_fraction|body-fraction|thermal-body-ratio|photosphere-fraction) DISK_GRMHD_DEBUG="body-ratio" ;;
        cloud-body-balance|skin-to-body|cloud-to-body) DISK_GRMHD_DEBUG="skin-body-balance" ;;
	    residual|phi-residual|data-residual|texture-residual) DISK_GRMHD_DEBUG="flow-residual" ;;
	  esac
	fi

canonicalize_mri_source_identity
apply_source_model_defaults
validate_mri_source_contract
if [[ "$CONFIGURATION" == "PreviewRelease" ]]; then
  if [[ "${BH_ALLOW_PREVIEW_FAST_MATH:-0}" != "1" ]]; then
    echo "error: PreviewRelease uses non-scientific Metal fast math and requires BH_ALLOW_PREVIEW_FAST_MATH=1" >&2
    exit 2
  fi
  if [[ "$SOURCE_MODEL_SET" -ne 1 || "$SOURCE_MODEL_VALUE" != "mri-shearing-box-disk-v1" || "$SOURCE_QUALITY_VALUE" != "preview" ]]; then
    echo "error: PreviewRelease is restricted to --source-model mri-shearing-box-disk-v1 --quality preview" >&2
    exit 2
  fi
  METAL_MATH_MODE_LABEL="fast-preview-non-scientific"
else
  METAL_MATH_MODE_LABEL="safe-precise"
fi
require_experimental_for_hidden_source
apply_science_regime_defaults
configure_grmhd_source_fidelity
validate_grmhd_physical_unit_request
validate_mri_source_contract
if [[ "${BH_TEST_VALIDATE_MRI_SOURCE_CONTRACT:-0}" == "1" ]]; then
  if [[ -n "${BH_TEST_MRI_SOURCE_CONTRACT_OUT:-}" ]]; then
    : > "$BH_TEST_MRI_SOURCE_CONTRACT_OUT"
    for arg in "${SWIFT_ARGS[@]}"; do
      printf '%s\n' "$arg" >> "$BH_TEST_MRI_SOURCE_CONTRACT_OUT"
    done
  fi
  exit 0
fi

# A temporal stack owns its base atlas; never discover/prepare another source.
if [[ -n "$DISK_ATLAS_STACK_VALUE" ]]; then
  if [[ -n "$DISK_HDF5_PATH" || -n "$DISK_HDF5_NEXT_PATH" || -n "$DISK_VOLUME_HDF5_PATH" || "$DISK_HDF5_SAMPLE" -eq 1 || "$DISK_PLUTO_MODE" -eq 1 ]]; then
    echo "error: --disk-atlas-stack cannot be combined with raw HDF5/PLUTO source preparation" >&2
    exit 2
  fi
  ensure_h5py_python
  if ! STACK_BASE_ATLAS="$("$PYTHON_BIN" - "$DISK_ATLAS_STACK_VALUE" "$DISK_ATLAS_VALUE" "$SCRIPT_DIR" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[3])
from build_shearing_box_atlas_stack import validate_stack_manifest
try:
    path = Path(sys.argv[1]).expanduser().resolve()
    manifest = validate_stack_manifest(path)
    first = min(manifest["frames"], key=lambda frame: frame["time"])
    base = (path.parent / first["path"]).resolve()
    if sys.argv[2] and Path(sys.argv[2]).expanduser().resolve() != base:
        raise ValueError("--disk-atlas must be the first frame of --disk-atlas-stack")
    print(base)
except (ValueError, OSError, KeyError, TypeError) as error:
    raise SystemExit(f"error: invalid --disk-atlas-stack: {error}")
PY
  )"; then
    exit 2
  fi
  DISK_ATLAS_VALUE="$STACK_BASE_ATLAS"
  DISK_ATLAS_SET=1
  SWIFT_ARGS+=(--disk-atlas "$DISK_ATLAS_VALUE")
fi

# Data-backed MRI source discovery. The GUI may omit --disk-hdf5 when its
# manifest default is absent; resolve a real local snapshot or a previously
# prepared atlas without ever substituting procedural/GRMHD data.
if [[ "$MRI_SOURCE_CONTRACT" -eq 1 && -z "$DISK_HDF5_PATH" && "$DISK_ATLAS_SET" -eq 0 ]]; then
  MRI_HDF5_CANDIDATES=()
  if [[ -n "${BH_MRI_SHEARING_BOX_HDF5:-}" ]]; then
    MRI_HDF5_CANDIDATES+=("$BH_MRI_SHEARING_BOX_HDF5")
  fi
  MRI_HDF5_CANDIDATES+=(
    "$ROOT_DIR/data/mri/shearing_box_snapshot.h5"
    "$ROOT_DIR/data/mri/shearing_box_snapshot.hdf5"
    "$ROOT_DIR/data/mri/shearing_box_snapshot.athdf"
  )
  for candidate in "$ROOT_DIR"/data/mri/*.h5 "$ROOT_DIR"/data/mri/*.hdf5 "$ROOT_DIR"/data/mri/*.athdf; do
    MRI_HDF5_CANDIDATES+=("$candidate")
  done
  for candidate in "${MRI_HDF5_CANDIDATES[@]}"; do
    if [[ -f "$candidate" ]]; then
      DISK_HDF5_PATH="$candidate"
      echo "info: MRI shearing-box snapshot auto-selected: $DISK_HDF5_PATH" >&2
      break
    fi
  done

  if [[ -z "$DISK_HDF5_PATH" ]]; then
    MRI_ATLAS_CANDIDATES=()
    if [[ -n "${BH_MRI_SHEARING_BOX_ATLAS:-}" ]]; then
      MRI_ATLAS_CANDIDATES+=("$BH_MRI_SHEARING_BOX_ATLAS")
    fi
    for candidate in "$ROOT_DIR"/data/mri/*.bin "$CACHE_ROOT"/mri_shearing_box_*.bin; do
      MRI_ATLAS_CANDIDATES+=("$candidate")
    done
    for candidate in "${MRI_ATLAS_CANDIDATES[@]}"; do
      if [[ -f "$candidate" && -f "${candidate}.json" ]] && validate_mri_atlas_artifact "$candidate"; then
        DISK_ATLAS_SET=1
        DISK_ATLAS_VALUE="$candidate"
        SWIFT_ARGS+=(--disk-atlas "$candidate")
        echo "info: cached MRI shearing-box atlas auto-selected: $DISK_ATLAS_VALUE" >&2
        break
      fi
    done
  fi
fi

if [[ "$DISK_PHYSICS_MODE_VALUE" == "grmhd" && -n "$MAX_STEPS_VALUE" ]]; then
  if awk -v x="$MAX_STEPS_VALUE" 'BEGIN { exit !(x < 1000) }'; then
    echo "warn: GRMHD volume tracing with maxSteps=$MAX_STEPS_VALUE may miss the emitting volume and render black; use the preset default or >=1000 for validation renders." >&2
  fi
fi

if [[ "$DISK_REPR_SET" -eq 1 ]]; then
  if [[ "$DISK_REPR_VALUE" == "2d" ]]; then
    if [[ "$DISK_MODE_ARG_PRESENT" -eq 1 && ( "$DISK_PHYSICS_MODE_VALUE" == "precision" || "$DISK_PHYSICS_MODE_VALUE" == "analysis" || "$DISK_PHYSICS_MODE_VALUE" == "pt" || "$DISK_PHYSICS_MODE_VALUE" == "grmhd" ) ]]; then
      echo "error: --disk-repr 2d cannot be combined with precision disk mode." >&2
      echo "hint: use --disk-repr 3d or switch --disk-mode to thin/thick." >&2
      exit 2
    fi
    if [[ "$DISK_MODE_ARG_PRESENT" -eq 0 ]]; then
      DISK_PHYSICS_MODE_VALUE="thin"
      SWIFT_ARGS+=(--disk-mode thin)
    fi
  else
    if [[ "$DISK_MODE_ARG_PRESENT" -eq 1 ]]; then
      case "$DISK_PHYSICS_MODE_VALUE" in
        precision|analysis|pt|grmhd) ;;
        *)
          echo "error: --disk-repr 3d requires precision or grmhd disk mode." >&2
          echo "hint: use --disk-mode precision|grmhd (or remove --disk-mode thin/thick)." >&2
          exit 2
          ;;
      esac
    else
      DISK_PHYSICS_MODE_VALUE="precision"
      SWIFT_ARGS+=(--disk-mode precision)
    fi

    if [[ "$PIPELINE_ARG_PRESENT" -eq 1 && "$PIPELINE_MODE" != "gpu-only" ]]; then
      echo "error: --disk-repr 3d requires --pipeline gpu-only." >&2
      echo "hint: remove --pipeline cpu-mixed (or use --gpu-only)." >&2
      exit 2
    fi
    if [[ "$PIPELINE_ARG_PRESENT" -eq 0 ]]; then
      PIPELINE_MODE="gpu-only"
    fi
  fi
fi

if [[ -n "$DISK_VOLUME_HDF5_PATH" ]]; then
  if [[ -z "$DISK_HDF5_PATH" ]]; then
    DISK_HDF5_PATH="$DISK_VOLUME_HDF5_PATH"
  elif [[ "$DISK_HDF5_PATH" != "$DISK_VOLUME_HDF5_PATH" ]]; then
    echo "warn: --disk-volume-hdf5 overrides --disk-hdf5 for volume build ($DISK_HDF5_PATH -> $DISK_VOLUME_HDF5_PATH)." >&2
  fi
fi

if [[ "$DISK_VOLUME_REQUESTED" -eq 1 ]]; then
  if [[ "$DISK_REPR_SET" -eq 1 && "$DISK_REPR_VALUE" != "3d" ]]; then
    echo "error: disk volume options require --disk-repr 3d." >&2
    exit 2
  fi
  if [[ "$DISK_MODE_ARG_PRESENT" -eq 1 ]]; then
    case "$DISK_PHYSICS_MODE_VALUE" in
      precision|analysis|pt|grmhd) ;;
      *)
        echo "error: disk volume options require --disk-mode precision or grmhd." >&2
        exit 2
        ;;
    esac
  else
    if [[ "$DISK_VOL0_SET" -eq 1 || "$DISK_VOL1_SET" -eq 1 ]]; then
      DISK_PHYSICS_MODE_VALUE="grmhd"
    else
      DISK_PHYSICS_MODE_VALUE="precision"
    fi
    DISK_MODE_ARG_PRESENT=1
    SWIFT_ARGS+=(--disk-mode "$DISK_PHYSICS_MODE_VALUE")
  fi
  if [[ "$PIPELINE_ARG_PRESENT" -eq 1 && "$PIPELINE_MODE" != "gpu-only" ]]; then
    echo "error: disk volume options require --pipeline gpu-only." >&2
    exit 2
  fi
  if [[ "$PIPELINE_ARG_PRESENT" -eq 0 ]]; then
    PIPELINE_MODE="gpu-only"
  fi
fi

EFFECTIVE_DISK_REPR="2d"
if [[ "$DISK_REPR_SET" -eq 1 ]]; then
  EFFECTIVE_DISK_REPR="$DISK_REPR_VALUE"
elif [[ "$DISK_PHYSICS_MODE_VALUE" == "precision" || "$DISK_PHYSICS_MODE_VALUE" == "analysis" || "$DISK_PHYSICS_MODE_VALUE" == "pt" || "$DISK_PHYSICS_MODE_VALUE" == "grmhd" ]]; then
  EFFECTIVE_DISK_REPR="3d"
fi

REQUESTED_DISK_MODEL=""
if [[ "$DISK_SOURCE_SET" -eq 1 ]]; then
  case "$DISK_SOURCE_VALUE" in
    flow)
      REQUESTED_DISK_MODEL="flow"
      ;;
    perlin)
      if [[ "$EFFECTIVE_DISK_REPR" == "3d" ]]; then
        echo "error: --disk-source perlin is a 2d path and cannot be combined with 3d representation." >&2
        echo "hint: use --disk-repr 2d or switch source to flow/hdf5/pluto." >&2
        exit 2
      fi
      REQUESTED_DISK_MODEL="perlin"
      ;;
    legacy-feb24|legacy-raw|legacy-raw-perlin|raw-perlin|feb24|legacy-582|legacy-ea08066)
      if [[ "$DISK_REPR_VALUE" == "3d" ]]; then
        echo "error: --disk-source legacy-feb24 is a 2d path and cannot be combined with 3d representation." >&2
        exit 2
      fi
      DISK_SOURCE_VALUE="legacy-feb24"
      REQUESTED_DISK_MODEL="legacy-feb24"
      ;;
    legacy-f552|perlin-classic|perlin-f552|flow-f552|cloud-f552|procedural-f552|f552)
      if [[ "$EFFECTIVE_DISK_REPR" == "3d" ]]; then
        echo "error: --disk-source legacy-f552 is a 2d path and cannot be combined with 3d representation." >&2
        echo "hint: use --disk-repr 2d or switch source to flow/hdf5/pluto." >&2
        exit 2
      fi
      REQUESTED_DISK_MODEL="legacy-f552"
      ;;
    legacy-periodic-thin|periodic-thin|legacy-936|legacy-cinema-thin)
      if [[ "$EFFECTIVE_DISK_REPR" == "3d" ]]; then
        echo "error: --disk-source legacy-periodic-thin is a 2d thin-disk path and cannot be combined with 3d representation." >&2
        echo "hint: use --disk-repr 2d or switch source to flow/hdf5/pluto." >&2
        exit 2
      fi
      REQUESTED_DISK_MODEL="legacy-periodic-thin"
      ;;
    perlin-ec7|legacy-ec7|ec7)
      if [[ "$EFFECTIVE_DISK_REPR" == "3d" ]]; then
        echo "error: --disk-source perlin-ec7 is a 2d path and cannot be combined with 3d representation." >&2
        echo "hint: use --disk-repr 2d or switch source to flow/hdf5/pluto." >&2
        exit 2
      fi
      REQUESTED_DISK_MODEL="perlin-ec7"
      ;;
    atlas)
      if [[ "$EFFECTIVE_DISK_REPR" == "3d" ]]; then
        echo "error: --disk-source atlas is a 2d path and cannot be combined with 3d representation." >&2
        echo "hint: use --disk-repr 2d or switch source to flow/hdf5/pluto." >&2
        exit 2
      fi
      REQUESTED_DISK_MODEL="atlas"
      ;;
    hdf5)
      if [[ -z "$DISK_HDF5_PATH" && "$DISK_PLUTO_MODE" -eq 0 && "$DISK_HDF5_SAMPLE" -eq 0 ]]; then
        DISK_HDF5_SAMPLE=1
        echo "info: --disk-source hdf5 requested without input, enabling --disk-hdf5-sample." >&2
      fi
      if [[ "$EFFECTIVE_DISK_REPR" == "3d" ]]; then
        DISK_HDF5_FLOW=1
        REQUESTED_DISK_MODEL="flow"
      else
        REQUESTED_DISK_MODEL="atlas"
      fi
      ;;
    pluto)
      DISK_PLUTO_MODE=1
      if [[ "$EFFECTIVE_DISK_REPR" == "3d" ]]; then
        DISK_HDF5_FLOW=1
        REQUESTED_DISK_MODEL="flow"
      else
        REQUESTED_DISK_MODEL="atlas"
      fi
      ;;
  esac
fi

case "$DISK_MODEL_VALUE" in
  grmhd-atlas|legacy-grmhd-atlas|legacy-hdf5-atlas|hdf5-atlas)
    if [[ "$EFFECTIVE_DISK_REPR" == "3d" ]]; then
      echo "error: --disk-model $DISK_MODEL_VALUE is a 2d atlas path and cannot be combined with 3d representation." >&2
      echo "hint: use --disk-repr 2d or switch to --disk-mode grmhd for volume GRMHD." >&2
      exit 2
    fi
    if [[ -z "$DISK_HDF5_PATH" && "$DISK_PLUTO_MODE" -eq 0 && "$DISK_HDF5_SAMPLE" -eq 0 && "$DISK_ATLAS_SET" -eq 0 ]]; then
      DISK_HDF5_SAMPLE=1
      echo "info: --disk-model $DISK_MODEL_VALUE requested without atlas/HDF5 input, enabling --disk-hdf5-sample." >&2
    fi
    DISK_MODEL_VALUE="atlas"
    ;;
esac

# If PLUTO/HDF5 is selected by direct flags in 3d mode, route to flow profile bridge.
if [[ "$EFFECTIVE_DISK_REPR" == "3d" && ( "$DISK_PLUTO_MODE" -eq 1 || -n "$DISK_HDF5_PATH" || "$DISK_HDF5_SAMPLE" -eq 1 ) ]]; then
  DISK_HDF5_FLOW=1
  if [[ -z "$REQUESTED_DISK_MODEL" ]]; then
    REQUESTED_DISK_MODEL="flow"
  fi
fi

if [[ -n "$REQUESTED_DISK_MODEL" ]]; then
  REQUESTED_DISK_MODEL_CANON="$(canonical_disk_model "$REQUESTED_DISK_MODEL")"
  if [[ "$DISK_MODEL_SET" -eq 1 ]]; then
    EXPLICIT_DISK_MODEL_CANON="$(canonical_disk_model "$DISK_MODEL_VALUE")"
    if [[ "$EXPLICIT_DISK_MODEL_CANON" != "$REQUESTED_DISK_MODEL_CANON" ]]; then
      echo "error: --disk-source $DISK_SOURCE_VALUE conflicts with explicit --disk-model $DISK_MODEL_VALUE." >&2
      echo "hint: remove one of them, or use --disk-source that matches the chosen model." >&2
      exit 2
    fi
  else
    DISK_MODEL_VALUE="$REQUESTED_DISK_MODEL_CANON"
    SWIFT_ARGS+=(--disk-model "$REQUESTED_DISK_MODEL_CANON")
  fi
fi

if [[ "$LOOK_SET" -eq 0 && -n "$PRESET_VALUE" && "$DISK_PHYSICS_MODE_VALUE" != "precision" && "$DISK_PHYSICS_MODE_VALUE" != "analysis" && "$DISK_PHYSICS_MODE_VALUE" != "pt" && "$DISK_PHYSICS_MODE_VALUE" != "grmhd" ]]; then
  set_look_arg "$PRESET_VALUE"
fi

is_precision_mode=0
if [[ "$DISK_PHYSICS_MODE_VALUE" == "precision" || "$DISK_PHYSICS_MODE_VALUE" == "analysis" || "$DISK_PHYSICS_MODE_VALUE" == "pt" ]]; then
  is_precision_mode=1
fi
is_grmhd_mode=0
if [[ "$DISK_PHYSICS_MODE_VALUE" == "grmhd" ]]; then
  is_grmhd_mode=1
fi

DISK_IC_SEED_VAL="${DISK_IC_SEED:-1337}"
DISK_IC_AMP_VAL="${DISK_IC_AMP:-0.0}"
DISK_IC_SCALE_VAL="${DISK_IC_SCALE:-12.0}"
if ! [[ "$DISK_IC_SEED_VAL" =~ ^-?[0-9]+$ ]]; then
  echo "error: --disk-ic-seed must be an integer" >&2
  exit 2
fi
if ! awk -v x="$DISK_IC_AMP_VAL" 'BEGIN { exit !(x >= 0.0) }'; then
  echo "error: --disk-ic-amp must be >= 0" >&2
  exit 2
fi
if ! awk -v x="$DISK_IC_SCALE_VAL" 'BEGIN { exit !(x > 0.0) }'; then
  echo "error: --disk-ic-scale must be > 0" >&2
  exit 2
fi
if awk -v x="$DISK_IC_AMP_VAL" 'BEGIN { exit !(x > 0.0) }'; then
  DISK_IC_ENABLE=1
fi

if [[ "$DISK_HDF5_SAMPLE" -eq 1 ]]; then
  if [[ -n "$DISK_HDF5_PATH" ]]; then
    echo "error: use either --disk-hdf5 or --disk-hdf5-sample, not both." >&2
    exit 2
  fi
  ensure_h5py_python
  HDF5_SAMPLE_SCRIPT="$SCRIPT_DIR/build_sample_hdf5.py"
  if [[ ! -f "$HDF5_SAMPLE_SCRIPT" ]]; then
    echo "error: HDF5 sample script not found: $HDF5_SAMPLE_SCRIPT" >&2
    exit 2
  fi
  HDF5_SAMPLE_CMD=(
    "$PYTHON_BIN" "$HDF5_SAMPLE_SCRIPT"
    --output "__OUTPUT__"
    --nr "$DISK_HDF5_SAMPLE_NR"
    --nth "$DISK_HDF5_SAMPLE_NTH"
    --nphi "$DISK_HDF5_SAMPLE_NPHI"
  )
  if [[ -n "$DISK_HDF5_SAMPLE_SPIN" ]]; then
    HDF5_SAMPLE_CMD+=(--spin "$DISK_HDF5_SAMPLE_SPIN")
  fi
  if [[ -n "$DISK_HDF5_SAMPLE_R_IN" ]]; then
    HDF5_SAMPLE_CMD+=(--r-in "$DISK_HDF5_SAMPLE_R_IN")
  fi
  if [[ -n "$DISK_HDF5_SAMPLE_R_MAX_PRESSURE" ]]; then
    HDF5_SAMPLE_CMD+=(--r-max-pressure "$DISK_HDF5_SAMPLE_R_MAX_PRESSURE")
  fi
  if [[ -n "$DISK_HDF5_SAMPLE_N_POLY" ]]; then
    HDF5_SAMPLE_CMD+=(--n-poly "$DISK_HDF5_SAMPLE_N_POLY")
  fi
  if [[ -n "$DISK_HDF5_SAMPLE_TARGET_BETA" ]]; then
    HDF5_SAMPLE_CMD+=(--target-beta "$DISK_HDF5_SAMPLE_TARGET_BETA")
  fi
  if [[ -n "$DISK_HDF5_SAMPLE_RHO_CUT_FRAC" ]]; then
    HDF5_SAMPLE_CMD+=(--rho-cut-frac "$DISK_HDF5_SAMPLE_RHO_CUT_FRAC")
  fi
  if [[ -n "$DISK_HDF5_SAMPLE_PERTURB" ]]; then
    HDF5_SAMPLE_CMD+=(--perturb "$DISK_HDF5_SAMPLE_PERTURB")
  fi
  if [[ -n "$DISK_HDF5_SAMPLE_SEED" ]]; then
    HDF5_SAMPLE_CMD+=(--seed "$DISK_HDF5_SAMPLE_SEED")
  fi
  if [[ -n "$DISK_HDF5_SAMPLE_SIGMA_MAX" ]]; then
    HDF5_SAMPLE_CMD+=(--sigma-max "$DISK_HDF5_SAMPLE_SIGMA_MAX")
  fi
  if [[ "$DISK_HDF5_SAMPLE_OUT_EXPLICIT" -eq 1 ]]; then
    DISK_HDF5_PATH="$DISK_HDF5_SAMPLE_OUT"
  else
    mkdir -p "$CACHE_ROOT"
    HDF5_SAMPLE_CACHE_KEY="$(compute_cache_key "${HDF5_SAMPLE_CMD[@]}")"
    DISK_HDF5_PATH="$CACHE_ROOT/hdf5_sample_${HDF5_SAMPLE_CACHE_KEY}.h5"
  fi

  log_section "Preprocess - HDF5 Sample"
  log_item "output" "$DISK_HDF5_PATH"
  log_item "nr,nth,nphi" "${DISK_HDF5_SAMPLE_NR},${DISK_HDF5_SAMPLE_NTH},${DISK_HDF5_SAMPLE_NPHI}"
  HDF5_SAMPLE_CMD[3]="$DISK_HDF5_PATH"
  if [[ -f "$DISK_HDF5_PATH" ]]; then
    log_item "cache" "hit"
  else
    log_item "cache" "miss"
    run_cached_build "$DISK_HDF5_PATH" "${HDF5_SAMPLE_CMD[@]}"
  fi
  if [[ ! -f "$DISK_HDF5_PATH" ]]; then
    echo "error: sample HDF5 was not created: $DISK_HDF5_PATH" >&2
    exit 2
  fi
fi

if [[ "$DISK_PLUTO_MODE" -eq 1 ]]; then
  DISK_HDF5_PRESET="pluto"
  if [[ -z "$DISK_HDF5_PATH" ]]; then
    DISK_HDF5_PATH="$(resolve_pluto_hdf5 "$ROOT_DIR")"
  fi
  if [[ -z "$DISK_HDF5_PATH" || ! -f "$DISK_HDF5_PATH" ]]; then
    ensure_h5py_python
    HDF5_SAMPLE_SCRIPT="$SCRIPT_DIR/build_sample_hdf5.py"
    if [[ ! -f "$HDF5_SAMPLE_SCRIPT" ]]; then
      echo "error: failed to resolve PLUTO HDF5 snapshot, and sample script is missing: $HDF5_SAMPLE_SCRIPT" >&2
      echo "hint: pass --disk-pluto-path <snapshot.h5> or set BH_PLUTO_HDF5." >&2
      exit 2
    fi
    TEMP_HDF5_SAMPLE="$(mktemp /tmp/blackhole_pluto_sample.XXXXXX).h5"
    DISK_HDF5_PATH="$TEMP_HDF5_SAMPLE"
    HDF5_SAMPLE_CMD=(
      "$PYTHON_BIN" "$HDF5_SAMPLE_SCRIPT"
      --output "$DISK_HDF5_PATH"
      --nr "$DISK_HDF5_SAMPLE_NR"
      --nth "$DISK_HDF5_SAMPLE_NTH"
      --nphi "$DISK_HDF5_SAMPLE_NPHI"
    )
    if [[ -n "$DISK_HDF5_SAMPLE_SPIN" ]]; then
      HDF5_SAMPLE_CMD+=(--spin "$DISK_HDF5_SAMPLE_SPIN")
    fi
    if [[ -n "$DISK_HDF5_SAMPLE_R_IN" ]]; then
      HDF5_SAMPLE_CMD+=(--r-in "$DISK_HDF5_SAMPLE_R_IN")
    fi
    if [[ -n "$DISK_HDF5_SAMPLE_R_MAX_PRESSURE" ]]; then
      HDF5_SAMPLE_CMD+=(--r-max-pressure "$DISK_HDF5_SAMPLE_R_MAX_PRESSURE")
    fi
    if [[ -n "$DISK_HDF5_SAMPLE_N_POLY" ]]; then
      HDF5_SAMPLE_CMD+=(--n-poly "$DISK_HDF5_SAMPLE_N_POLY")
    fi
    if [[ -n "$DISK_HDF5_SAMPLE_TARGET_BETA" ]]; then
      HDF5_SAMPLE_CMD+=(--target-beta "$DISK_HDF5_SAMPLE_TARGET_BETA")
    fi
    if [[ -n "$DISK_HDF5_SAMPLE_RHO_CUT_FRAC" ]]; then
      HDF5_SAMPLE_CMD+=(--rho-cut-frac "$DISK_HDF5_SAMPLE_RHO_CUT_FRAC")
    fi
    if [[ -n "$DISK_HDF5_SAMPLE_PERTURB" ]]; then
      HDF5_SAMPLE_CMD+=(--perturb "$DISK_HDF5_SAMPLE_PERTURB")
    fi
    if [[ -n "$DISK_HDF5_SAMPLE_SEED" ]]; then
      HDF5_SAMPLE_CMD+=(--seed "$DISK_HDF5_SAMPLE_SEED")
    fi
    if [[ -n "$DISK_HDF5_SAMPLE_SIGMA_MAX" ]]; then
      HDF5_SAMPLE_CMD+=(--sigma-max "$DISK_HDF5_SAMPLE_SIGMA_MAX")
    fi
    "${HDF5_SAMPLE_CMD[@]}"
    if [[ ! -f "$DISK_HDF5_PATH" ]]; then
      echo "error: failed to resolve PLUTO HDF5 snapshot and auto sample generation failed." >&2
      exit 2
    fi
    echo "warn: no PLUTO HDF5 snapshot found. using auto-generated sample: $DISK_HDF5_PATH" >&2
  fi
fi

if [[ -n "$DISK_HDF5_PATH" ]]; then
  case "$DISK_HDF5_PRESET" in
    auto|"")
      ;;
    pluto)
      [[ -z "$DISK_HDF5_R_KEY" ]] && DISK_HDF5_R_KEY="x1v"
      [[ -z "$DISK_HDF5_PHI_KEY" ]] && DISK_HDF5_PHI_KEY="x3v"
      [[ -z "$DISK_HDF5_RHO_KEY" ]] && DISK_HDF5_RHO_KEY="rho"
      [[ -z "$DISK_HDF5_TEMP_KEY" ]] && DISK_HDF5_TEMP_KEY="prs"
      [[ -z "$DISK_HDF5_VR_KEY" ]] && DISK_HDF5_VR_KEY="vx1"
      [[ -z "$DISK_HDF5_VPHI_KEY" ]] && DISK_HDF5_VPHI_KEY="vx3"
      ;;
    grmhd-photosphere|photosphere)
      DISK_HDF5_ATLAS_MODE="photosphere"
      [[ -z "$DISK_HDF5_PHOTOSPHERE_H_OVER_R" ]] && DISK_HDF5_PHOTOSPHERE_H_OVER_R="0.08"
      [[ -z "$DISK_HDF5_PHOTOSPHERE_CONTRAST" ]] && DISK_HDF5_PHOTOSPHERE_CONTRAST="1.55"
      [[ -z "$DISK_HDF5_PHOTOSPHERE_MAX_RATIO" ]] && DISK_HDF5_PHOTOSPHERE_MAX_RATIO="8.0"
      [[ -z "$DISK_HDF5_PHOTOSPHERE_VELOCITY_SOURCE" ]] && DISK_HDF5_PHOTOSPHERE_VELOCITY_SOURCE="none"
      [[ -z "$DISK_HDF5_PHOTOSPHERE_CORONA_MIX" ]] && DISK_HDF5_PHOTOSPHERE_CORONA_MIX="0.0"
      [[ -z "$DISK_HDF5_PHOTOSPHERE_CORONA_H_OVER_R" ]] && DISK_HDF5_PHOTOSPHERE_CORONA_H_OVER_R="0.35"
      ;;
    *)
      echo "error: --disk-hdf5-preset must be one of auto, pluto, grmhd-photosphere" >&2
      exit 2
      ;;
  esac
fi

case "$DISK_HDF5_ATLAS_MODE" in
  slice|photosphere) ;;
  *)
    echo "error: --disk-hdf5-atlas-mode must be one of slice, photosphere" >&2
    exit 2
    ;;
esac
if [[ -n "$DISK_HDF5_PHOTOSPHERE_VELOCITY_SOURCE" ]]; then
  case "$DISK_HDF5_PHOTOSPHERE_VELOCITY_SOURCE" in
    none|data) ;;
    *)
      echo "error: --disk-hdf5-photosphere-velocity-source must be one of none, data" >&2
      exit 2
      ;;
  esac
fi

if [[ "$DISK_IC_ENABLE" -eq 1 && -n "$DISK_HDF5_PATH" ]]; then
  if [[ ! -f "$DISK_HDF5_PATH" ]]; then
    echo "error: HDF5 IC perturb input not found: $DISK_HDF5_PATH" >&2
    exit 2
  fi
  ensure_h5py_python
  TEMP_HDF5_IC_MAIN="$(mktemp /tmp/blackhole_hdf5_ic_main.XXXXXX).h5"
  log_section "Preprocess - HDF5 IC Perturb"
  log_item "input" "$DISK_HDF5_PATH"
  log_item "output" "$TEMP_HDF5_IC_MAIN"
  log_item "seed,amp,scale" "${DISK_IC_SEED_VAL},${DISK_IC_AMP_VAL},${DISK_IC_SCALE_VAL}"
  apply_hdf5_ic_perturb "$DISK_HDF5_PATH" "$TEMP_HDF5_IC_MAIN"
  if [[ ! -f "$TEMP_HDF5_IC_MAIN" ]]; then
    echo "error: HDF5 IC perturbation did not produce output: $TEMP_HDF5_IC_MAIN" >&2
    exit 2
  fi
  GRMHD_NATIVE_INPUT_TRANSFORMED=1
  DISK_HDF5_PATH="$TEMP_HDF5_IC_MAIN"
fi

if [[ "$DISK_VOLUME_SET" -eq 1 && -n "$DISK_VOLUME_HDF5_PATH" ]]; then
  echo "warn: --disk-volume is set; --disk-volume-hdf5 is ignored." >&2
fi

VOLUME_HDF5_SOURCE=""
if [[ "$DISK_VOLUME_SET" -eq 0 && "$DISK_VOL0_SET" -eq 0 && "$DISK_VOL1_SET" -eq 0 ]]; then
  if [[ -n "$DISK_VOLUME_HDF5_PATH" ]]; then
    VOLUME_HDF5_SOURCE="$DISK_VOLUME_HDF5_PATH"
  elif [[ ( "$is_precision_mode" -eq 1 || "$is_grmhd_mode" -eq 1 ) && -n "$DISK_HDF5_PATH" ]]; then
    VOLUME_HDF5_SOURCE="$DISK_HDF5_PATH"
  fi
fi
if [[ -n "$DISK_HDF5_PHOTOSPHERE_CORONA_MIX" ]]; then
  if ! awk -v x="$DISK_HDF5_PHOTOSPHERE_CORONA_MIX" 'BEGIN { exit !(x >= 0.0 && x <= 1.0) }'; then
    echo "error: --disk-hdf5-photosphere-corona-mix must be in [0,1]" >&2
    exit 2
  fi
fi
if [[ -n "$DISK_HDF5_PHOTOSPHERE_CORONA_H_OVER_R" ]]; then
  if ! awk -v x="$DISK_HDF5_PHOTOSPHERE_CORONA_H_OVER_R" 'BEGIN { exit !(x > 0.0) }'; then
    echo "error: --disk-hdf5-photosphere-corona-h-over-r must be > 0" >&2
    exit 2
  fi
fi
if ! awk -v x="$DISK_GRMHD_R_WARP" 'BEGIN { exit !(x > 0.0) }'; then
  echo "error: --disk-grmhd-r-warp must be > 0" >&2
  exit 2
fi
if [[ -n "$DISK_GRMHD_PHI_RESIDUAL_SMOOTH" ]]; then
  if ! awk -v x="$DISK_GRMHD_PHI_RESIDUAL_SMOOTH" 'BEGIN { exit !(x >= 0.0 && x <= 1.0) }'; then
    echo "error: --disk-grmhd-phi-residual-smooth must be in [0,1]" >&2
    exit 2
  fi
fi
if [[ -n "$DISK_GRMHD_PHI_RESIDUAL_SMOOTH_PASSES" ]]; then
  if ! [[ "$DISK_GRMHD_PHI_RESIDUAL_SMOOTH_PASSES" =~ ^[0-9]+$ ]]; then
    echo "error: --disk-grmhd-phi-residual-smooth-passes must be an integer >= 0" >&2
    exit 2
  fi
fi
if [[ -n "$DISK_GRMHD_RZ_RESIDUAL_SMOOTH" ]]; then
  if ! awk -v x="$DISK_GRMHD_RZ_RESIDUAL_SMOOTH" 'BEGIN { exit !(x >= 0.0 && x <= 1.0) }'; then
    echo "error: --disk-grmhd-rz-residual-smooth must be in [0,1]" >&2
    exit 2
  fi
fi
if [[ -n "$DISK_GRMHD_RZ_RESIDUAL_SMOOTH_PASSES" ]]; then
  if ! [[ "$DISK_GRMHD_RZ_RESIDUAL_SMOOTH_PASSES" =~ ^[0-9]+$ ]]; then
    echo "error: --disk-grmhd-rz-residual-smooth-passes must be an integer >= 0" >&2
    exit 2
  fi
fi

if [[ "$DISK_IC_ENABLE" -eq 1 && -z "$DISK_HDF5_PATH" && -z "$VOLUME_HDF5_SOURCE" ]]; then
  echo "warn: --disk-ic-* options were provided but no HDF5 source is active; IC perturbation is skipped." >&2
fi

if [[ "$DISK_VOLUME_SET" -eq 0 && "$DISK_VOL0_SET" -eq 0 && "$DISK_VOL1_SET" -eq 0 && -z "$VOLUME_HDF5_SOURCE" ]]; then
  case "$SCIENCE_REGIME_VALUE" in
    dngr-volume|interstellar-volume|thin-volume|photosphere-volume|volumetric-thin|legacy-thin-disk-preset-default|thin-disk-preset-default|legacy-dngr-thin-preset)
      THIN_VOLUME_SCRIPT="$SCRIPT_DIR/build_thin_photosphere_volume.py"
      if [[ ! -f "$THIN_VOLUME_SCRIPT" ]]; then
        echo "error: thin photosphere volume script not found: $THIN_VOLUME_SCRIPT" >&2
        exit 2
      fi
      mkdir -p "$CACHE_ROOT"
      THIN_VOLUME_Z="${DISK_VOLUME_Z_MAX:-0.16}"
      if [[ "$DISK_VOLUME_OUT_EXPLICIT" -eq 1 ]]; then
        DISK_VOLUME_VALUE="$DISK_VOLUME_OUT"
      else
        THIN_VOLUME_CACHE_KEY="$(compute_cache_key \
          "$THIN_VOLUME_SCRIPT" "$(file_stamp "$THIN_VOLUME_SCRIPT")" \
	          "$DISK_VOLUME_NR" "$DISK_VOLUME_NPHI" "$DISK_VOLUME_NZ" "$THIN_VOLUME_Z" \
	          "r=2.15:22.0" "warp=0.72" "h=0.055:0.045:0.070" "contrast=1.05" "radial-wave=v2" "vortices=v1" "heating=v1" "streams=v1" "continuum=v1")"
        DISK_VOLUME_VALUE="$CACHE_ROOT/thin_photosphere_${THIN_VOLUME_CACHE_KEY}.bin"
      fi

      THIN_VOLUME_CMD=(
        "$PYTHON_BIN" "$THIN_VOLUME_SCRIPT"
        --output "$DISK_VOLUME_VALUE"
        --nr "$DISK_VOLUME_NR"
        --nphi "$DISK_VOLUME_NPHI"
        --nz "$DISK_VOLUME_NZ"
	        --z-max "$THIN_VOLUME_Z"
	        --contrast "1.05"
	        --continuum-floor "0.26"
      )

      log_section "Preprocess - Thin Photosphere Volume"
      log_item "output" "$DISK_VOLUME_VALUE"
      log_item "nr,nphi,nz" "${DISK_VOLUME_NR},${DISK_VOLUME_NPHI},${DISK_VOLUME_NZ}"
      log_item "z_max" "$THIN_VOLUME_Z"
      log_item "model" "surrogate disk-space participating medium"
      if [[ -f "$DISK_VOLUME_VALUE" && -f "${DISK_VOLUME_VALUE}.json" ]]; then
        log_item "cache" "hit"
      else
        log_item "cache" "miss"
        run_cached_build "$DISK_VOLUME_VALUE" "${THIN_VOLUME_CMD[@]}"
      fi
      if [[ ! -f "$DISK_VOLUME_VALUE" || ! -f "${DISK_VOLUME_VALUE}.json" ]]; then
        echo "error: thin photosphere volume build did not produce output + metadata." >&2
        exit 2
      fi
      DISK_VOLUME_SET=1
      ;;
  esac
fi

if [[ -n "$VOLUME_HDF5_SOURCE" ]]; then
  if [[ ! -f "$VOLUME_HDF5_SOURCE" ]]; then
    echo "error: HDF5 source for disk volume not found: $VOLUME_HDF5_SOURCE" >&2
    exit 2
  fi

  if [[ "$DISK_IC_ENABLE" -eq 1 && "$VOLUME_HDF5_SOURCE" != "$DISK_HDF5_PATH" ]]; then
    ensure_h5py_python
    TEMP_HDF5_IC_VOLUME="$(mktemp /tmp/blackhole_hdf5_ic_volume.XXXXXX).h5"
    log_section "Preprocess - HDF5 IC Perturb (Volume Source)"
    log_item "input" "$VOLUME_HDF5_SOURCE"
    log_item "output" "$TEMP_HDF5_IC_VOLUME"
    log_item "seed,amp,scale" "${DISK_IC_SEED_VAL},${DISK_IC_AMP_VAL},${DISK_IC_SCALE_VAL}"
    apply_hdf5_ic_perturb "$VOLUME_HDF5_SOURCE" "$TEMP_HDF5_IC_VOLUME"
    if [[ ! -f "$TEMP_HDF5_IC_VOLUME" ]]; then
      echo "error: HDF5 IC perturbation did not produce volume source output: $TEMP_HDF5_IC_VOLUME" >&2
      exit 2
    fi
    GRMHD_NATIVE_INPUT_TRANSFORMED=1
    VOLUME_HDF5_SOURCE="$TEMP_HDF5_IC_VOLUME"
  fi

  if [[ "$is_grmhd_mode" -eq 1 ]]; then
    GRMHD_VOLUME_SCRIPT="$SCRIPT_DIR/build_grmhd_volumes.py"
    if [[ ! -f "$GRMHD_VOLUME_SCRIPT" ]]; then
      echo "error: GRMHD volume script not found: $GRMHD_VOLUME_SCRIPT" >&2
      exit 2
    fi
    ensure_h5py_python

    if [[ -n "$DISK_HDF5_NEXT_PATH" ]]; then
      # Native format 2 is a frozen fast-light snapshot contract.  Even an
      # endpoint blend selection opts into the temporal pipeline, whose
      # source identity/slow-light semantics have not been certified.
      GRMHD_NATIVE_INPUT_TRANSFORMED=1
      if [[ ! -f "$DISK_HDF5_NEXT_PATH" ]]; then
        echo "error: --disk-hdf5-next input not found: $DISK_HDF5_NEXT_PATH" >&2
        exit 2
      fi
      GRMHD_TIME_BLEND="${DISK_HDF5_TIME_BLEND:-0.0}"
      if ! awk -v x="$GRMHD_TIME_BLEND" 'BEGIN { exit !(x >= 0.0 && x <= 1.0) }'; then
        echo "error: --disk-hdf5-time-blend must be in [0,1]" >&2
        exit 2
      fi
      if awk -v x="$GRMHD_TIME_BLEND" 'BEGIN { exit !(x > 0.0 && x < 1.0) }'; then
        GRMHD_BLEND_SCRIPT="$SCRIPT_DIR/blend_hdf5_snapshots.py"
        if [[ ! -f "$GRMHD_BLEND_SCRIPT" ]]; then
          echo "error: GRMHD HDF5 blend script not found: $GRMHD_BLEND_SCRIPT" >&2
          exit 2
        fi
        mkdir -p "$CACHE_ROOT"
        GRMHD_BLEND_KEY="$(compute_cache_key \
          "$GRMHD_BLEND_SCRIPT" "$(file_stamp "$GRMHD_BLEND_SCRIPT")" \
          "$VOLUME_HDF5_SOURCE" "$(file_stamp "$VOLUME_HDF5_SOURCE")" \
          "$DISK_HDF5_NEXT_PATH" "$(file_stamp "$DISK_HDF5_NEXT_PATH")" \
          "$GRMHD_TIME_BLEND")"
        GRMHD_BLEND_HDF5="$CACHE_ROOT/grmhd_blend_${GRMHD_BLEND_KEY}.h5"
        log_section "Preprocess - GRMHD HDF5 Temporal Blend"
        log_item "input" "$VOLUME_HDF5_SOURCE"
        log_item "input_next" "$DISK_HDF5_NEXT_PATH"
        log_item "time_blend" "$GRMHD_TIME_BLEND"
        log_item "output" "$GRMHD_BLEND_HDF5"
        if [[ -f "$GRMHD_BLEND_HDF5" ]]; then
          log_item "cache" "hit"
        else
          log_item "cache" "miss"
          run_cached_build "$GRMHD_BLEND_HDF5" \
            "$PYTHON_BIN" "$GRMHD_BLEND_SCRIPT" \
            --input "$VOLUME_HDF5_SOURCE" \
            --input-next "$DISK_HDF5_NEXT_PATH" \
            --output "$GRMHD_BLEND_HDF5" \
            --time-blend "$GRMHD_TIME_BLEND"
        fi
        if [[ ! -f "$GRMHD_BLEND_HDF5" ]]; then
          echo "error: GRMHD HDF5 temporal blend did not produce output: $GRMHD_BLEND_HDF5" >&2
          exit 2
        fi
        VOLUME_HDF5_SOURCE="$GRMHD_BLEND_HDF5"
      elif awk -v x="$GRMHD_TIME_BLEND" 'BEGIN { exit !(x >= 1.0) }'; then
        log_section "Preprocess - GRMHD HDF5 Temporal Blend"
        log_item "input" "$VOLUME_HDF5_SOURCE"
        log_item "input_next" "$DISK_HDF5_NEXT_PATH"
        log_item "time_blend" "$GRMHD_TIME_BLEND"
        log_item "output" "using input_next directly"
        VOLUME_HDF5_SOURCE="$DISK_HDF5_NEXT_PATH"
      fi
    fi

    GRMHD_NATIVE_METAL_VALIDATOR="$ROOT_DIR/scripts/validate_grmhd_native_runtime_metal.py"
    GRMHD_NATIVE_CONTRACT="$ROOT_DIR/docs/realism/native_hdf5_runtime_sampling_contract_v1.json"
    GRMHD_NATIVE_BINARY64_ORACLE="$ROOT_DIR/scripts/validate_grmhd_native_runtime_sampling.py"
    GRMHD_NATIVE_INTEGRAL_METAL="$ROOT_DIR/Blackhole/integral.metal"
    GRMHD_NATIVE_VOLUME_RT_METAL="$ROOT_DIR/Blackhole/Metal/volume_rt.metal"
    GRMHD_NATIVE_GR_MATH_METAL="$ROOT_DIR/Blackhole/Metal/gr_math.metal"
    GRMHD_RENDERER_SOURCE_LIST="$ROOT_DIR/scripts/renderer_product_pair_inputs.xcfilelist"
    GRMHD_RENDERER_SOURCE_AGGREGATE_SHA256=""
    GRMHD_SOURCE_SHA256="$(file_sha256 "$VOLUME_HDF5_SOURCE")"
    GRMHD_VOLUME_MODE="derived-v1"
    GRMHD_NATIVE_SOURCE_KIND=""
    GRMHD_NATIVE_STRUCTURE_MESSAGE="not inspected because the active render policy is outside format 2"

    if grmhd_native_runtime_candidate 1; then
      if GRMHD_NATIVE_STRUCTURE_MESSAGE="$(grmhd_native_hdf5_structurally_eligible "$VOLUME_HDF5_SOURCE" 2>&1)"; then
        GRMHD_NATIVE_SOURCE_SPIN="$(grmhd_native_hdf5_source_spin "$VOLUME_HDF5_SOURCE")"
        if [[ "$METRIC_VALUE" != "kerr" ]]; then
          if [[ "$METRIC_EXPLICIT" -eq 1 ]] || swift_arg_present --metric; then
            echo "error: native HARM HDF5 declares Kerr a/M=$GRMHD_NATIVE_SOURCE_SPIN but the renderer metric is $METRIC_VALUE" >&2
            exit 2
          fi
          METRIC_VALUE="kerr"
          SWIFT_ARGS+=(--metric "kerr")
          echo "info: native HARM HDF5 auto-selected --metric kerr" >&2
        fi
        if swift_arg_present --spin; then
          GRMHD_RENDERER_SPIN="$(swift_arg_value_or_default --spin 0)"
          if ! awk -v renderer="$GRMHD_RENDERER_SPIN" -v source="$GRMHD_NATIVE_SOURCE_SPIN" \
              'BEGIN { d=renderer-source; if (d < 0) d=-d; exit !(d <= 2.0e-7) }'; then
            echo "error: renderer --spin $GRMHD_RENDERER_SPIN disagrees with native HARM source a/M=$GRMHD_NATIVE_SOURCE_SPIN" >&2
            exit 2
          fi
        else
          SWIFT_ARGS+=(--spin "$GRMHD_NATIVE_SOURCE_SPIN")
          echo "info: native HARM HDF5 auto-selected --spin $GRMHD_NATIVE_SOURCE_SPIN" >&2
        fi
        if ! grmhd_native_runtime_candidate; then
          echo "error: native HDF5 auto-geometry resolution did not satisfy its own strict runtime gate: $GRMHD_NATIVE_SELECTION_REASON" >&2
          exit 2
        fi
        GRMHD_VOLUME_MODE="native-v2"
        for native_inert_key in \
          --disk-orbital-boost \
          --disk-radial-drift \
          --disk-turbulence \
          --disk-orbital-boost-inner \
          --disk-orbital-boost-outer \
          --disk-radial-drift-inner \
          --disk-radial-drift-outer \
          --disk-turbulence-inner \
          --disk-turbulence-outer \
          --pcd-structure-scale \
          --pcd-spiral-amp \
          --pcd-clump-contrast \
          --pcd-hot-crescent; do
          set_swift_arg_value "$native_inert_key" "0"
        done
        echo "info: native HARM source disabled procedural flow/turbulence/spiral/clump/crescent controls" >&2
        if [[ "$GRMHD_SOURCE_SHA256" == "80c258fbdae757409179b5dfcdb216ad33b9fc6d50866f441b36f08e950dc7ba" ]]; then
          GRMHD_NATIVE_SOURCE_KIND="public"
        else
          GRMHD_NATIVE_SOURCE_KIND="external"
        fi
        if ! [[ "$GRMHD_NATIVE_ATTEST_QUERIES" =~ ^[0-9]+$ ]] ||
           ! awk -v x="$GRMHD_NATIVE_ATTEST_QUERIES" 'BEGIN { exit !(x >= 96) }'; then
          echo "error: BH_GRMHD_NATIVE_ATTEST_QUERIES must be an integer >= 96" >&2
          exit 2
        fi
        for required_path in \
          "$GRMHD_NATIVE_METAL_VALIDATOR" \
          "$GRMHD_NATIVE_CONTRACT" \
          "$GRMHD_NATIVE_BINARY64_ORACLE" \
          "$GRMHD_NATIVE_INTEGRAL_METAL" \
          "$GRMHD_NATIVE_VOLUME_RT_METAL" \
          "$GRMHD_NATIVE_GR_MATH_METAL" \
          "$GRMHD_RENDERER_SOURCE_LIST"; do
          if [[ ! -f "$required_path" ]]; then
            echo "error: native GRMHD validation dependency is missing: $required_path" >&2
            exit 2
          fi
        done
        if ! command -v xcrun >/dev/null 2>&1 ||
           ! xcrun -f metal >/dev/null 2>&1 ||
           ! xcrun -f swiftc >/dev/null 2>&1; then
          echo "error: native GRMHD format 2 requires the Apple Metal and Swift toolchains for actual-GPU attestation" >&2
          exit 2
        fi
        GRMHD_RENDERER_SOURCE_AGGREGATE_SHA256="$(renderer_source_aggregate_sha256)"
      else
        GRMHD_NATIVE_SELECTION_REASON="the HDF5 primitive/grid contract is ineligible: $GRMHD_NATIVE_STRUCTURE_MESSAGE"
      fi
    fi

    if [[ "$DISK_VOL0_SET" -eq 0 ]]; then
      mkdir -p "$CACHE_ROOT"
      DISK_VOL0_SET=1
    fi
    if [[ "$DISK_VOL1_SET" -eq 0 ]]; then
      DISK_VOL1_SET=1
    fi
    if [[ "$DISK_META_SET" -eq 0 ]]; then
      DISK_META_SET=1
    fi

    if [[ -z "$DISK_VOL0_VALUE" && -z "$DISK_VOL1_VALUE" && -z "$DISK_META_VALUE" ]]; then
      GRMHD_CACHE_INPUTS=(
        "$VOLUME_HDF5_SOURCE" "$GRMHD_SOURCE_SHA256"
        "$GRMHD_VOLUME_SCRIPT" "$(file_sha256 "$GRMHD_VOLUME_SCRIPT")"
        "$GRMHD_VOLUME_MODE"
        "$DISK_GRMHD_NR" "$DISK_GRMHD_NPHI" "$DISK_GRMHD_NZ" "$DISK_GRMHD_NATIVE_3D" "$DISK_GRMHD_VELOCITY_MODE" \
        "$DISK_HDF5_R_TO_RS" "$DISK_HDF5_R_KEY" "$DISK_HDF5_PHI_KEY" "$DISK_HDF5_THETA_KEY" \
        "$DISK_HDF5_RHO_KEY" "$DISK_HDF5_TEMP_KEY" "$DISK_HDF5_U0_KEY" "$DISK_HDF5_VR_KEY" "$DISK_HDF5_VPHI_KEY" \
        "$DISK_HDF5_VZ_KEY" "$DISK_HDF5_BR_KEY" "$DISK_HDF5_BPHI_KEY" "$DISK_HDF5_BZ_KEY" \
        "$DISK_HDF5_THETA_INDEX" "$DISK_HDF5_THETA_AVERAGE" "$DISK_GRMHD_Z_MAX" "$DISK_GRMHD_R_WARP" "$DISK_GRMHD_U_TO_THETAE" \
        "$DISK_GRMHD_ELECTRON_MODEL" "$DISK_GRMHD_ELECTRON_R_LOW" "$DISK_GRMHD_ELECTRON_R_HIGH" "$DISK_GRMHD_ADIABATIC_GAMMA" \
        "$DISK_GRMHD_U_TO_THETAE_SET" "$DISK_GRMHD_ELECTRON_MODEL_SET" "$DISK_GRMHD_ELECTRON_R_LOW_SET" "$DISK_GRMHD_ELECTRON_R_HIGH_SET" "$DISK_GRMHD_ADIABATIC_GAMMA_SET" \
        "$DISK_GRMHD_PHYSICAL_UNITS" "$GRMHD_BLACK_HOLE_MASS_KG" "$GRMHD_TARGET_MDOT_KG_S" "$GRMHD_TARGET_MDOT_EDD" \
        "$GRMHD_EDDINGTON_EFFICIENCY" "$DISK_GRMHD_MDOT_CODE" "$DISK_GRMHD_MDOT_CODE_PROVENANCE" \
        "$DISK_GRMHD_RHO0_G_CM3" "$DISK_GRMHD_M_UNIT_G" \
        "$DISK_GRMHD_COMPOSITION" "$DISK_GRMHD_HYDROGEN_MASS_FRACTION" \
        "$GRMHD_SOURCE_FIDELITY_POLICY" \
        "$DISK_GRMHD_PHI_CONTRAST" "$DISK_GRMHD_PHI_CONTRAST_MAX_RATIO" \
        "$DISK_GRMHD_PHI_RESIDUAL_SMOOTH" "$DISK_GRMHD_PHI_RESIDUAL_SMOOTH_PASSES" \
        "$DISK_GRMHD_RZ_RESIDUAL_SMOOTH" "$DISK_GRMHD_RZ_RESIDUAL_SMOOTH_PASSES"
      )
      if [[ "$GRMHD_VOLUME_MODE" == "native-v2" ]]; then
        GRMHD_CACHE_INPUTS+=(
          "$GRMHD_NATIVE_ATTEST_QUERIES" "$GRMHD_NATIVE_SOURCE_KIND"
          "$GRMHD_NATIVE_METAL_VALIDATOR" "$(file_sha256 "$GRMHD_NATIVE_METAL_VALIDATOR")"
          "$GRMHD_NATIVE_CONTRACT" "$(file_sha256 "$GRMHD_NATIVE_CONTRACT")"
          "$GRMHD_NATIVE_BINARY64_ORACLE" "$(file_sha256 "$GRMHD_NATIVE_BINARY64_ORACLE")"
          "$GRMHD_NATIVE_INTEGRAL_METAL" "$(file_sha256 "$GRMHD_NATIVE_INTEGRAL_METAL")"
          "$GRMHD_NATIVE_VOLUME_RT_METAL" "$(file_sha256 "$GRMHD_NATIVE_VOLUME_RT_METAL")"
          "$GRMHD_NATIVE_GR_MATH_METAL" "$(file_sha256 "$GRMHD_NATIVE_GR_MATH_METAL")"
          "$GRMHD_RENDERER_SOURCE_LIST" "$(file_sha256 "$GRMHD_RENDERER_SOURCE_LIST")"
          "rendererSourceAggregate=$GRMHD_RENDERER_SOURCE_AGGREGATE_SHA256"
        )
      fi
      GRMHD_CACHE_KEY="$(compute_cache_key "${GRMHD_CACHE_INPUTS[@]}")"
      DISK_VOL0_VALUE="$CACHE_ROOT/grmhd_${GRMHD_CACHE_KEY}.vol0.bin"
      DISK_VOL1_VALUE="$CACHE_ROOT/grmhd_${GRMHD_CACHE_KEY}.vol1.bin"
      DISK_META_VALUE="$CACHE_ROOT/grmhd_${GRMHD_CACHE_KEY}.meta.json"
    fi

    GRMHD_CACHE_READY="${DISK_META_VALUE}.ready"
    if [[ "$GRMHD_VOLUME_MODE" == "native-v2" ]]; then
      GRMHD_NATIVE_REPORT_DIR="${DISK_META_VALUE}.native-metal"
    else
      GRMHD_NATIVE_REPORT_DIR=""
    fi

    GRMHD_VOLUME_CMD=(
      "$PYTHON_BIN" "$GRMHD_VOLUME_SCRIPT"
      --input "$VOLUME_HDF5_SOURCE"
      --vol0 "$DISK_VOL0_VALUE"
      --vol1 "$DISK_VOL1_VALUE"
      --meta "$DISK_META_VALUE"
      --nr "$DISK_GRMHD_NR"
      --nphi "$DISK_GRMHD_NPHI"
      --nz "$DISK_GRMHD_NZ"
      --r-warp "$DISK_GRMHD_R_WARP"
      --native-3d "$DISK_GRMHD_NATIVE_3D"
      --velocity-mode "$DISK_GRMHD_VELOCITY_MODE"
      --electron-model "$DISK_GRMHD_ELECTRON_MODEL"
      --physical-units "$DISK_GRMHD_PHYSICAL_UNITS"
      --black-hole-mass-kg "$GRMHD_BLACK_HOLE_MASS_KG"
      --source-fidelity-policy "$GRMHD_SOURCE_FIDELITY_POLICY"
    )
    if [[ "$GRMHD_VOLUME_MODE" == "native-v2" ]]; then
      GRMHD_VOLUME_CMD+=(--runtime-native-primitives)
    fi
    if [[ "$DISK_GRMHD_ADIABATIC_GAMMA_SET" -eq 1 ]]; then
      GRMHD_VOLUME_CMD+=(--adiabatic-gamma "$DISK_GRMHD_ADIABATIC_GAMMA")
    fi
    if [[ "$DISK_GRMHD_ELECTRON_R_LOW_SET" -eq 1 ]]; then
      GRMHD_VOLUME_CMD+=(--electron-r-low "$DISK_GRMHD_ELECTRON_R_LOW")
    fi
    if [[ "$DISK_GRMHD_ELECTRON_R_HIGH_SET" -eq 1 ]]; then
      GRMHD_VOLUME_CMD+=(--electron-r-high "$DISK_GRMHD_ELECTRON_R_HIGH")
    fi
    if [[ -n "$GRMHD_TARGET_MDOT_KG_S" ]]; then
      GRMHD_VOLUME_CMD+=(--target-mdot-kg-s "$GRMHD_TARGET_MDOT_KG_S")
    fi
    if [[ -n "$GRMHD_TARGET_MDOT_EDD" ]]; then
      GRMHD_VOLUME_CMD+=(--target-mdot-edd "$GRMHD_TARGET_MDOT_EDD")
    fi
    if [[ -n "$GRMHD_EDDINGTON_EFFICIENCY" ]]; then
      GRMHD_VOLUME_CMD+=(--eddington-efficiency "$GRMHD_EDDINGTON_EFFICIENCY")
    fi
    if [[ -n "$DISK_GRMHD_MDOT_CODE" ]]; then
      GRMHD_VOLUME_CMD+=(--mdot-code "$DISK_GRMHD_MDOT_CODE")
    fi
    if [[ -n "$DISK_GRMHD_MDOT_CODE_PROVENANCE" ]]; then
      GRMHD_VOLUME_CMD+=(--mdot-code-provenance "$DISK_GRMHD_MDOT_CODE_PROVENANCE")
    fi
    if [[ -n "$DISK_GRMHD_RHO0_G_CM3" ]]; then
      GRMHD_VOLUME_CMD+=(--rho0-g-cm3 "$DISK_GRMHD_RHO0_G_CM3")
    fi
    if [[ -n "$DISK_GRMHD_M_UNIT_G" ]]; then
      GRMHD_VOLUME_CMD+=(--m-unit-g "$DISK_GRMHD_M_UNIT_G")
    fi
    if [[ "$DISK_GRMHD_COMPOSITION" != "auto" ]]; then
      GRMHD_VOLUME_CMD+=(--composition "$DISK_GRMHD_COMPOSITION")
    fi
    if [[ -n "$DISK_GRMHD_HYDROGEN_MASS_FRACTION" ]]; then
      GRMHD_VOLUME_CMD+=(--hydrogen-mass-fraction "$DISK_GRMHD_HYDROGEN_MASS_FRACTION")
    fi
    if [[ -n "$DISK_HDF5_R_TO_RS" ]]; then
      GRMHD_VOLUME_CMD+=(--r-to-rs "$DISK_HDF5_R_TO_RS")
    fi
    if [[ -n "$DISK_HDF5_R_KEY" ]]; then
      GRMHD_VOLUME_CMD+=(--r-key "$DISK_HDF5_R_KEY")
    fi
    if [[ -n "$DISK_HDF5_PHI_KEY" ]]; then
      GRMHD_VOLUME_CMD+=(--phi-key "$DISK_HDF5_PHI_KEY")
    fi
    if [[ -n "$DISK_HDF5_THETA_KEY" ]]; then
      GRMHD_VOLUME_CMD+=(--theta-key "$DISK_HDF5_THETA_KEY")
    fi
    if [[ -n "$DISK_HDF5_RHO_KEY" ]]; then
      GRMHD_VOLUME_CMD+=(--rho-key "$DISK_HDF5_RHO_KEY")
    fi
    if [[ -n "$DISK_HDF5_TEMP_KEY" ]]; then
      GRMHD_VOLUME_CMD+=(--thetae-key "$DISK_HDF5_TEMP_KEY")
    fi
    if [[ -n "$DISK_HDF5_U0_KEY" ]]; then
      GRMHD_VOLUME_CMD+=(--u0-key "$DISK_HDF5_U0_KEY")
    fi
    if [[ -n "$DISK_HDF5_VR_KEY" ]]; then
      GRMHD_VOLUME_CMD+=(--vr-key "$DISK_HDF5_VR_KEY")
    fi
    if [[ -n "$DISK_HDF5_VPHI_KEY" ]]; then
      GRMHD_VOLUME_CMD+=(--vphi-key "$DISK_HDF5_VPHI_KEY")
    fi
    if [[ -n "$DISK_HDF5_VZ_KEY" ]]; then
      GRMHD_VOLUME_CMD+=(--vz-key "$DISK_HDF5_VZ_KEY")
    fi
    if [[ -n "$DISK_HDF5_BR_KEY" ]]; then
      GRMHD_VOLUME_CMD+=(--br-key "$DISK_HDF5_BR_KEY")
    fi
    if [[ -n "$DISK_HDF5_BPHI_KEY" ]]; then
      GRMHD_VOLUME_CMD+=(--bphi-key "$DISK_HDF5_BPHI_KEY")
    fi
    if [[ -n "$DISK_HDF5_BZ_KEY" ]]; then
      GRMHD_VOLUME_CMD+=(--bz-key "$DISK_HDF5_BZ_KEY")
    fi
    if [[ -n "$DISK_HDF5_THETA_INDEX" ]]; then
      GRMHD_VOLUME_CMD+=(--theta-index "$DISK_HDF5_THETA_INDEX")
    fi
    if [[ "$DISK_HDF5_THETA_AVERAGE" -eq 1 ]]; then
      GRMHD_VOLUME_CMD+=(--theta-average)
    fi
    if [[ -n "$DISK_GRMHD_Z_MAX" ]]; then
      GRMHD_VOLUME_CMD+=(--z-max "$DISK_GRMHD_Z_MAX")
    fi
    if [[ -n "$DISK_GRMHD_U_TO_THETAE" ]]; then
      GRMHD_VOLUME_CMD+=(--u-to-thetae "$DISK_GRMHD_U_TO_THETAE")
    fi
    if [[ -n "$DISK_GRMHD_PHI_CONTRAST" ]]; then
      GRMHD_VOLUME_CMD+=(--phi-contrast "$DISK_GRMHD_PHI_CONTRAST")
    fi
    if [[ -n "$DISK_GRMHD_PHI_CONTRAST_MAX_RATIO" ]]; then
      GRMHD_VOLUME_CMD+=(--phi-contrast-max-ratio "$DISK_GRMHD_PHI_CONTRAST_MAX_RATIO")
    fi
    if [[ -n "$DISK_GRMHD_PHI_RESIDUAL_SMOOTH" ]]; then
      GRMHD_VOLUME_CMD+=(--phi-residual-smooth "$DISK_GRMHD_PHI_RESIDUAL_SMOOTH")
    fi
    if [[ -n "$DISK_GRMHD_PHI_RESIDUAL_SMOOTH_PASSES" ]]; then
      GRMHD_VOLUME_CMD+=(--phi-residual-smooth-passes "$DISK_GRMHD_PHI_RESIDUAL_SMOOTH_PASSES")
    fi
    if [[ -n "$DISK_GRMHD_RZ_RESIDUAL_SMOOTH" ]]; then
      GRMHD_VOLUME_CMD+=(--rz-residual-smooth "$DISK_GRMHD_RZ_RESIDUAL_SMOOTH")
    fi
    if [[ -n "$DISK_GRMHD_RZ_RESIDUAL_SMOOTH_PASSES" ]]; then
      GRMHD_VOLUME_CMD+=(--rz-residual-smooth-passes "$DISK_GRMHD_RZ_RESIDUAL_SMOOTH_PASSES")
    fi

    # Reproducibility/validation hook analogous to BH_PRINT_CMD.  It exits
    # before HDF5 conversion or renderer build and records one argument per
    # line, so validators can audit the actual source-bridge policy.
    if [[ -n "${BH_PRINT_GRMHD_PREPROCESS_CMD:-}" ]]; then
      : > "$BH_PRINT_GRMHD_PREPROCESS_CMD"
      for cmd_arg in "${GRMHD_VOLUME_CMD[@]}"; do
        printf '%s\n' "$cmd_arg" >> "$BH_PRINT_GRMHD_PREPROCESS_CMD"
      done
      exit 0
    fi

    log_section "Preprocess - GRMHD Volumes"
    log_item "input" "$VOLUME_HDF5_SOURCE"
    log_item "vol0" "$DISK_VOL0_VALUE"
    log_item "vol1" "$DISK_VOL1_VALUE"
    log_item "meta" "$DISK_META_VALUE"
    log_item "nr,nphi,nz" "${DISK_GRMHD_NR},${DISK_GRMHD_NPHI},${DISK_GRMHD_NZ}"
    log_item "r_warp" "$DISK_GRMHD_R_WARP"
    log_item "native3d" "$DISK_GRMHD_NATIVE_3D"
    log_item "electron_model" "${DISK_GRMHD_ELECTRON_MODEL},Rlow=${DISK_GRMHD_ELECTRON_R_LOW},Rhigh=${DISK_GRMHD_ELECTRON_R_HIGH}"
    log_item "source_fidelity" "$GRMHD_SOURCE_FIDELITY_POLICY"
    log_item "physical_units" "$DISK_GRMHD_PHYSICAL_UNITS (hash-bound renderer scale bridge)"
    log_item "volume_format" "$GRMHD_VOLUME_MODE"
    log_item "native_selection" "$GRMHD_NATIVE_SELECTION_REASON"
    if [[ "$GRMHD_VOLUME_MODE" == "native-v2" ]]; then
      log_item "native_structure" "$GRMHD_NATIVE_STRUCTURE_MESSAGE"
      log_item "native_actual_metal" "$GRMHD_NATIVE_REPORT_DIR/validation.json"
      log_item "native_queries" "$GRMHD_NATIVE_ATTEST_QUERIES"
    fi
    if [[ "$DISK_GRMHD_PHYSICAL_UNITS" == "calibrated" ]]; then
      echo "warn: GRMHD unit factors are hash-bound and consumed by the strict scale bridge; output remains scoped/diagnostic and cannot claim absolute flux or general scientific promotion." >&2
    fi
    if [[ -n "$DISK_GRMHD_PHI_CONTRAST" ]]; then
      log_item "phi_contrast" "$DISK_GRMHD_PHI_CONTRAST"
    fi
    if [[ -n "$DISK_GRMHD_PHI_CONTRAST_MAX_RATIO" ]]; then
      log_item "phi_contrast_max_ratio" "$DISK_GRMHD_PHI_CONTRAST_MAX_RATIO"
    fi
    if [[ -n "$DISK_GRMHD_PHI_RESIDUAL_SMOOTH" ]]; then
      log_item "phi_residual_smooth" "$DISK_GRMHD_PHI_RESIDUAL_SMOOTH"
    fi
    if [[ -n "$DISK_GRMHD_PHI_RESIDUAL_SMOOTH_PASSES" ]]; then
      log_item "phi_residual_smooth_passes" "$DISK_GRMHD_PHI_RESIDUAL_SMOOTH_PASSES"
    fi
    if [[ -n "$DISK_GRMHD_RZ_RESIDUAL_SMOOTH" ]]; then
      log_item "rz_residual_smooth" "$DISK_GRMHD_RZ_RESIDUAL_SMOOTH"
    fi
    if [[ -n "$DISK_GRMHD_RZ_RESIDUAL_SMOOTH_PASSES" ]]; then
      log_item "rz_residual_smooth_passes" "$DISK_GRMHD_RZ_RESIDUAL_SMOOTH_PASSES"
    fi
    if validate_grmhd_volume_cache_artifact \
        "$DISK_VOL0_VALUE" "$DISK_VOL1_VALUE" "$DISK_META_VALUE" \
        "$VOLUME_HDF5_SOURCE" "$GRMHD_VOLUME_MODE" >/dev/null 2>&1; then
      log_item "cache" "hit"
    else
      log_item "cache" "miss"
      # A ready sentinel is only a publication marker, never evidence by
      # itself.  Remove it after the full artifact check fails; the paired
      # products are removed only while holding the cache lock.
      rm -f "$GRMHD_CACHE_READY"
      run_cached_build "$GRMHD_CACHE_READY" \
        rebuild_grmhd_volume_set_locked \
        "$DISK_VOL0_VALUE" "$DISK_VOL1_VALUE" "$DISK_META_VALUE" \
        "$VOLUME_HDF5_SOURCE" "$GRMHD_VOLUME_MODE" \
        "$GRMHD_NATIVE_REPORT_DIR" "$GRMHD_NATIVE_SOURCE_KIND" \
        "$GRMHD_NATIVE_METAL_VALIDATOR" \
        "${GRMHD_VOLUME_CMD[@]}"
    fi
    if ! validate_grmhd_volume_cache_artifact \
        "$DISK_VOL0_VALUE" "$DISK_VOL1_VALUE" "$DISK_META_VALUE" \
        "$VOLUME_HDF5_SOURCE" "$GRMHD_VOLUME_MODE"; then
      echo "error: GRMHD volume bridge did not produce a validated vol0/vol1/meta/attestation set." >&2
      exit 2
    fi
    if [[ "$GRMHD_SOURCE_FIDELITY_POLICY" == "source-faithful" ]]; then
      validate_grmhd_source_fidelity_metadata "$DISK_META_VALUE"
    fi
    if [[ "$DISK_GRMHD_PHYSICAL_UNITS" == "calibrated" ]]; then
      validate_grmhd_physical_units_metadata "$DISK_META_VALUE"
    fi
    "$PYTHON_BIN" - "$DISK_META_VALUE" <<'PY' >&2 || true
import json
import sys

meta_path = sys.argv[1]
with open(meta_path, "r", encoding="utf-8") as f:
    meta = json.load(f)

stats = meta.get("stats", {})
phi = stats.get("phiVariation", {})

def fmt_var(name):
    v = phi.get(name, {})
    if not v:
        return None
    return (
        f"{name}:p50={v.get('medianRelStd', 0.0):.4g},"
        f"p95={v.get('p95RelStd', 0.0):.4g},"
        f"profile={v.get('profileRelStd', 0.0):.4g}"
    )

parts = [p for p in (fmt_var("rho"), fmt_var("thetae"), fmt_var("betaMagnitude"), fmt_var("bMagnitude")) if p]
if parts:
    print("  grmhd_phi_variation  " + " ".join(parts))
    thetae_prescription = meta.get("thetaePrescription", {})
    if thetae_prescription:
        etype = thetae_prescription.get("type", "unknown")
        resolved = thetae_prescription.get("resolvedModel", "")
        suffix = f" resolved={resolved}" if resolved else ""
        stats = thetae_prescription.get("stats", {})
        if stats:
            print(
                "  grmhd_thetae_prescription  "
                f"type={etype}{suffix} "
                f"thetaeP50={stats.get('thetaeMedian', 0.0):.4g} "
                f"thetaeP95={stats.get('thetaeP95', 0.0):.4g} "
                f"betaP50={stats.get('plasmaBetaMedian', 0.0):.4g}"
            )
        else:
            print(f"  grmhd_thetae_prescription  type={etype}{suffix}")
    radial = meta.get("radialRange", {})
    if radial:
        print(
            "  grmhd_radial_range  "
            f"mode={radial.get('mode', 'unknown')} "
            f"sourceRMax={radial.get('sourceRMax', 0.0):.4g} "
            f"selectedRMax={radial.get('selectedRMax', meta.get('rNormMax', 0.0)):.4g}"
        )
    rho_p95 = phi.get("rho", {}).get("p95RelStd", 0.0)
    thetae_p95 = phi.get("thetae", {}).get("p95RelStd", 0.0)
    beta_p95 = phi.get("betaMagnitude", {}).get("p95RelStd", 0.0)
    b_p95 = phi.get("bMagnitude", {}).get("p95RelStd", 0.0)
    if max(rho_p95, thetae_p95, beta_p95, b_p95) < 0.02:
        print(
            "warn: GRMHD source is nearly axisymmetric in phi; visible flow texture will be weak unless the input snapshot contains stronger non-axisymmetric structure.",
            file=sys.stderr,
        )
    suitability = meta.get("suitability", {})
    if suitability:
        rating = suitability.get("rating", "unknown")
        flow = suitability.get("flowPhiP95", 0.0)
        dyn = suitability.get("dynamicsPhiP95", 0.0)
        print(f"  grmhd_snapshot_suitability  rating={rating} flowPhiP95={flow:.4g} dynamicsPhiP95={dyn:.4g}")
        for warning in suitability.get("warnings", []):
            print(f"warn: GRMHD snapshot suitability: {warning}", file=sys.stderr)
if meta.get("syntheticB", False):
    print("warn: GRMHD magnetic field is synthetic; synchrotron/magnetization diagnostics are not physically predictive.", file=sys.stderr)
PY
  else
    HDF5_VOLUME_SCRIPT="$SCRIPT_DIR/build_hdf5_volume.py"
    if [[ ! -f "$HDF5_VOLUME_SCRIPT" ]]; then
      echo "error: HDF5 volume script not found: $HDF5_VOLUME_SCRIPT" >&2
      exit 2
    fi
    ensure_h5py_python

    if [[ "$DISK_VOLUME_OUT_EXPLICIT" -eq 1 ]]; then
      DISK_VOLUME_VALUE="$DISK_VOLUME_OUT"
    else
      TEMP_HDF5_VOLUME="$(mktemp /tmp/blackhole_hdf5_volume.XXXXXX).bin"
      DISK_VOLUME_VALUE="$TEMP_HDF5_VOLUME"
    fi

    HDF5_VOLUME_CMD=(
      "$PYTHON_BIN" "$HDF5_VOLUME_SCRIPT"
      --input "$VOLUME_HDF5_SOURCE"
      --output "$DISK_VOLUME_VALUE"
      --nr "$DISK_VOLUME_NR"
      --nphi "$DISK_VOLUME_NPHI"
      --nz "$DISK_VOLUME_NZ"
    )
  if [[ -n "$DISK_HDF5_R_TO_RS" ]]; then
    HDF5_VOLUME_CMD+=(--r-to-rs "$DISK_HDF5_R_TO_RS")
  fi
  if [[ -n "$DISK_HDF5_KEPLER_GM" ]]; then
    HDF5_VOLUME_CMD+=(--kepler-gm "$DISK_HDF5_KEPLER_GM")
  fi
  if [[ -n "$DISK_HDF5_R_KEY" ]]; then
    HDF5_VOLUME_CMD+=(--r-key "$DISK_HDF5_R_KEY")
  fi
  if [[ -n "$DISK_HDF5_PHI_KEY" ]]; then
    HDF5_VOLUME_CMD+=(--phi-key "$DISK_HDF5_PHI_KEY")
  fi
  if [[ -n "$DISK_HDF5_RHO_KEY" ]]; then
    HDF5_VOLUME_CMD+=(--rho-key "$DISK_HDF5_RHO_KEY")
  fi
  if [[ -n "$DISK_HDF5_TEMP_KEY" ]]; then
    HDF5_VOLUME_CMD+=(--temp-key "$DISK_HDF5_TEMP_KEY")
  fi
  if [[ -n "$DISK_HDF5_VR_KEY" ]]; then
    HDF5_VOLUME_CMD+=(--vr-key "$DISK_HDF5_VR_KEY")
  fi
  if [[ -n "$DISK_HDF5_VPHI_KEY" ]]; then
    HDF5_VOLUME_CMD+=(--vphi-key "$DISK_HDF5_VPHI_KEY")
  fi
  if [[ -n "$DISK_HDF5_THETA_INDEX" ]]; then
    HDF5_VOLUME_CMD+=(--theta-index "$DISK_HDF5_THETA_INDEX")
  fi
  if [[ "$DISK_HDF5_THETA_AVERAGE" -eq 1 ]]; then
    HDF5_VOLUME_CMD+=(--theta-average)
  fi
  if [[ "$DISK_HDF5_DENSITY_LOG" -eq 1 ]]; then
    HDF5_VOLUME_CMD+=(--density-log)
  fi
  if [[ "$DISK_HDF5_TEMP_IS_SCALE" -eq 1 ]]; then
    HDF5_VOLUME_CMD+=(--temp-is-scale)
  fi
  if [[ "$DISK_HDF5_VR_IS_RATIO" -eq 1 ]]; then
    HDF5_VOLUME_CMD+=(--vr-is-ratio)
  fi
  if [[ "$DISK_HDF5_VPHI_IS_SCALE" -eq 1 ]]; then
    HDF5_VOLUME_CMD+=(--vphi-is-scale)
  fi
  if [[ -n "$DISK_HDF5_DENSITY_P_LO" ]]; then
    HDF5_VOLUME_CMD+=(--density-p-lo "$DISK_HDF5_DENSITY_P_LO")
  fi
  if [[ -n "$DISK_HDF5_DENSITY_P_HI" ]]; then
    HDF5_VOLUME_CMD+=(--density-p-hi "$DISK_HDF5_DENSITY_P_HI")
  fi
  if [[ -n "$DISK_VOLUME_Z_MAX" ]]; then
    HDF5_VOLUME_CMD+=(--z-max "$DISK_VOLUME_Z_MAX")
  fi

  log_section "Preprocess - HDF5 Volume"
  log_item "input" "$VOLUME_HDF5_SOURCE"
  log_item "volume_out" "$DISK_VOLUME_VALUE"
  log_item "nr,nphi,nz" "${DISK_VOLUME_NR},${DISK_VOLUME_NPHI},${DISK_VOLUME_NZ}"
  "${HDF5_VOLUME_CMD[@]}"
  if [[ ! -f "$DISK_VOLUME_VALUE" ]]; then
    echo "error: HDF5 volume bridge did not produce volume: $DISK_VOLUME_VALUE" >&2
    exit 2
  fi
  DISK_VOLUME_SET=1
  fi
fi

USE_HDF5_FLOW_BRIDGE=0
if [[ -n "$DISK_HDF5_PATH" ]]; then
  if [[ "$is_grmhd_mode" -eq 0 && ( "$DISK_HDF5_FLOW" -eq 1 || "$is_precision_mode" -eq 1 ) ]]; then
    USE_HDF5_FLOW_BRIDGE=1
  fi
fi

if [[ "$USE_HDF5_FLOW_BRIDGE" -eq 1 ]]; then
  if [[ "$DISK_ATLAS_SET" -eq 1 ]]; then
    echo "error: --disk-atlas cannot be combined with HDF5 flow bridge (--disk-hdf5-flow or precision+--disk-hdf5)." >&2
    exit 2
  fi
  case "$DISK_MODEL_VALUE" in
    auto|flow|procedural|legacy|noise) ;;
    *)
      echo "error: HDF5 flow bridge requires flow/auto disk model. remove --disk-model $DISK_MODEL_VALUE or use --disk-model flow." >&2
      exit 2
      ;;
  esac

  HDF5_FLOW_SCRIPT="$SCRIPT_DIR/build_hdf5_flow_profile.py"
  if [[ ! -f "$HDF5_FLOW_SCRIPT" ]]; then
    echo "error: HDF5 flow profile script not found: $HDF5_FLOW_SCRIPT" >&2
    exit 2
  fi
  ensure_h5py_python
  TEMP_HDF5_FLOW_PROFILE="$(mktemp /tmp/blackhole_hdf5_flow.XXXXXX).json"
  HDF5_FLOW_CMD=(
    "$PYTHON_BIN" "$HDF5_FLOW_SCRIPT"
    --input "$DISK_HDF5_PATH"
    --output "$TEMP_HDF5_FLOW_PROFILE"
  )
  if [[ -n "$DISK_HDF5_R_TO_RS" ]]; then
    HDF5_FLOW_CMD+=(--r-to-rs "$DISK_HDF5_R_TO_RS")
  fi
  if [[ -n "$DISK_HDF5_KEPLER_GM" ]]; then
    HDF5_FLOW_CMD+=(--kepler-gm "$DISK_HDF5_KEPLER_GM")
  fi
  if [[ -n "$DISK_HDF5_R_KEY" ]]; then
    HDF5_FLOW_CMD+=(--r-key "$DISK_HDF5_R_KEY")
  fi
  if [[ -n "$DISK_HDF5_PHI_KEY" ]]; then
    HDF5_FLOW_CMD+=(--phi-key "$DISK_HDF5_PHI_KEY")
  fi
  if [[ -n "$DISK_HDF5_RHO_KEY" ]]; then
    HDF5_FLOW_CMD+=(--rho-key "$DISK_HDF5_RHO_KEY")
  fi
  if [[ -n "$DISK_HDF5_VR_KEY" ]]; then
    HDF5_FLOW_CMD+=(--vr-key "$DISK_HDF5_VR_KEY")
  fi
  if [[ -n "$DISK_HDF5_VPHI_KEY" ]]; then
    HDF5_FLOW_CMD+=(--vphi-key "$DISK_HDF5_VPHI_KEY")
  fi
  if [[ -n "$DISK_HDF5_THETA_INDEX" ]]; then
    HDF5_FLOW_CMD+=(--theta-index "$DISK_HDF5_THETA_INDEX")
  fi
  if [[ "$DISK_HDF5_THETA_AVERAGE" -eq 1 ]]; then
    HDF5_FLOW_CMD+=(--theta-average)
  fi

  log_section "Preprocess - HDF5 Flow"
  log_item "input" "$DISK_HDF5_PATH"
  log_item "preset" "$DISK_HDF5_PRESET"
  log_item "profile" "$TEMP_HDF5_FLOW_PROFILE"
  if [[ -n "$DISK_HDF5_R_KEY" || -n "$DISK_HDF5_PHI_KEY" || -n "$DISK_HDF5_RHO_KEY" || -n "$DISK_HDF5_VR_KEY" || -n "$DISK_HDF5_VPHI_KEY" ]]; then
    log_item "keys" "r=${DISK_HDF5_R_KEY:-auto},phi=${DISK_HDF5_PHI_KEY:-auto},rho=${DISK_HDF5_RHO_KEY:-auto},vr=${DISK_HDF5_VR_KEY:-auto},vphi=${DISK_HDF5_VPHI_KEY:-auto}"
  fi
  "${HDF5_FLOW_CMD[@]}"
  if [[ ! -f "$TEMP_HDF5_FLOW_PROFILE" ]]; then
    echo "error: HDF5 flow bridge did not produce profile: $TEMP_HDF5_FLOW_PROFILE" >&2
    exit 2
  fi

  FLOW_RECO_LINE="$("$PYTHON_BIN" - "$TEMP_HDF5_FLOW_PROFILE" <<'PY'
import json, sys
p = json.load(open(sys.argv[1], "r", encoding="utf-8"))
r = p.get("recommend", {})
orbital = float(r.get("disk_orbital_boost", 1.0))
radial = float(r.get("disk_radial_drift", 0.02))
turb = float(r.get("disk_turbulence", 0.30))
step = float(r.get("disk_flow_step", 0.22))
steps = int(r.get("disk_flow_steps", 8))
print(
    f"{orbital:.8f} "
    f"{radial:.8f} "
    f"{turb:.8f} "
    f"{step:.8f} "
    f"{steps} "
    f"{float(r.get('disk_orbital_boost_inner', orbital)):.8f} "
    f"{float(r.get('disk_orbital_boost_outer', orbital)):.8f} "
    f"{float(r.get('disk_radial_drift_inner', radial)):.8f} "
    f"{float(r.get('disk_radial_drift_outer', radial)):.8f} "
    f"{float(r.get('disk_turbulence_inner', turb)):.8f} "
    f"{float(r.get('disk_turbulence_outer', turb)):.8f}"
)
PY
)"
  read -r FLOW_ORBITAL FLOW_RADIAL FLOW_TURB FLOW_STEP FLOW_STEPS \
    FLOW_ORBITAL_INNER FLOW_ORBITAL_OUTER FLOW_RADIAL_INNER FLOW_RADIAL_OUTER FLOW_TURB_INNER FLOW_TURB_OUTER <<< "$FLOW_RECO_LINE"

  if [[ "$DISK_ORBITAL_BOOST_SET" -eq 0 ]]; then
    SWIFT_ARGS+=(--disk-orbital-boost "$FLOW_ORBITAL")
  fi
  if [[ "$DISK_RADIAL_DRIFT_SET" -eq 0 ]]; then
    SWIFT_ARGS+=(--disk-radial-drift "$FLOW_RADIAL")
  fi
  if [[ "$DISK_TURBULENCE_SET" -eq 0 ]]; then
    SWIFT_ARGS+=(--disk-turbulence "$FLOW_TURB")
  fi
  if [[ "$DISK_ORBITAL_BOOST_INNER_SET" -eq 0 ]]; then
    SWIFT_ARGS+=(--disk-orbital-boost-inner "$FLOW_ORBITAL_INNER")
  fi
  if [[ "$DISK_ORBITAL_BOOST_OUTER_SET" -eq 0 ]]; then
    SWIFT_ARGS+=(--disk-orbital-boost-outer "$FLOW_ORBITAL_OUTER")
  fi
  if [[ "$DISK_RADIAL_DRIFT_INNER_SET" -eq 0 ]]; then
    SWIFT_ARGS+=(--disk-radial-drift-inner "$FLOW_RADIAL_INNER")
  fi
  if [[ "$DISK_RADIAL_DRIFT_OUTER_SET" -eq 0 ]]; then
    SWIFT_ARGS+=(--disk-radial-drift-outer "$FLOW_RADIAL_OUTER")
  fi
  if [[ "$DISK_TURBULENCE_INNER_SET" -eq 0 ]]; then
    SWIFT_ARGS+=(--disk-turbulence-inner "$FLOW_TURB_INNER")
  fi
  if [[ "$DISK_TURBULENCE_OUTER_SET" -eq 0 ]]; then
    SWIFT_ARGS+=(--disk-turbulence-outer "$FLOW_TURB_OUTER")
  fi
  if [[ "$DISK_FLOW_STEP_SET" -eq 0 ]]; then
    SWIFT_ARGS+=(--disk-flow-step "$FLOW_STEP")
  fi
  if [[ "$DISK_FLOW_STEPS_SET" -eq 0 ]]; then
    SWIFT_ARGS+=(--disk-flow-steps "$FLOW_STEPS")
  fi

  log_item "flow_orbital" "$FLOW_ORBITAL"
  log_item "flow_radial" "$FLOW_RADIAL"
  log_item "flow_turb" "$FLOW_TURB"
  log_item "flow_orbital_io" "$FLOW_ORBITAL_INNER / $FLOW_ORBITAL_OUTER"
  log_item "flow_radial_io" "$FLOW_RADIAL_INNER / $FLOW_RADIAL_OUTER"
  log_item "flow_turb_io" "$FLOW_TURB_INNER / $FLOW_TURB_OUTER"
  log_item "flow_step" "$FLOW_STEP"
  log_item "flow_steps" "$FLOW_STEPS"
fi

# Prebuilt GRMHD volume pairs bypass the HDF5 builder above, so their metadata
# must independently prove the same neutral bridge contract before a public
# data-backed diagnostic can consume them.
if [[ "$GRMHD_SOURCE_FIDELITY_POLICY" == "source-faithful" &&
      ( "$DISK_VOL0_SET" -eq 1 || "$DISK_VOL1_SET" -eq 1 ) ]]; then
  if [[ "$DISK_META_SET" -ne 1 || -z "$DISK_META_VALUE" || ! -f "$DISK_META_VALUE" ]]; then
    echo "error: source-faithful GRMHD prebuilt volumes require --disk-meta with sourceFidelity provenance." >&2
    exit 2
  fi
  validate_grmhd_source_fidelity_metadata "$DISK_META_VALUE"
fi

if [[ "$DISK_GRMHD_PHYSICAL_UNITS" == "calibrated" &&
      ( "$DISK_VOL0_SET" -eq 1 || "$DISK_VOL1_SET" -eq 1 ) ]]; then
  if [[ "$DISK_META_SET" -ne 1 || -z "$DISK_META_VALUE" || ! -f "$DISK_META_VALUE" ]]; then
    echo "error: calibrated GRMHD prebuilt volumes require --disk-meta with physicalUnitsV1 provenance." >&2
    exit 2
  fi
  validate_grmhd_physical_units_metadata "$DISK_META_VALUE"
fi

if [[ -n "$DISK_HDF5_PATH" && "$USE_HDF5_FLOW_BRIDGE" -eq 0 && "$is_grmhd_mode" -eq 0 ]]; then
  if [[ "$MRI_SOURCE_CONTRACT" -eq 1 ]]; then
    HDF5_BUILD_SCRIPT="$SCRIPT_DIR/build_shearing_box_atlas.py"
  else
    HDF5_BUILD_SCRIPT="$SCRIPT_DIR/build_grmhd_atlas.py"
  fi
  if [[ ! -f "$HDF5_BUILD_SCRIPT" ]]; then
    echo "error: HDF5 bridge script not found: $HDF5_BUILD_SCRIPT" >&2
    exit 2
  fi
  ensure_h5py_python
  if [[ ! -f "$DISK_HDF5_PATH" ]]; then
    echo "error: --disk-hdf5 input not found: $DISK_HDF5_PATH" >&2
    exit 2
  fi
  if [[ -n "$DISK_HDF5_NEXT_PATH" && ! -f "$DISK_HDF5_NEXT_PATH" ]]; then
    echo "error: --disk-hdf5-next input not found: $DISK_HDF5_NEXT_PATH" >&2
    exit 2
  fi

  HDF5_ATLAS_W="${DISK_ATLAS_WIDTH_VALUE:-1024}"
  HDF5_ATLAS_H="${DISK_ATLAS_HEIGHT_VALUE:-512}"
  HDF5_R_MIN="${DISK_ATLAS_R_MIN_VALUE:-1.0}"
  HDF5_R_MAX="${DISK_ATLAS_R_MAX_VALUE:-9.0}"
  HDF5_R_WARP="${DISK_ATLAS_R_WARP_VALUE:-0.65}"

  MRI_ATLAS_CACHE=0
  if [[ "$DISK_HDF5_OUT_EXPLICIT" -eq 0 ]]; then
    if [[ "$MRI_SOURCE_CONTRACT" -eq 1 ]]; then
      mkdir -p "$CACHE_ROOT"
      MRI_ATLAS_CACHE_KEY="$(compute_cache_key \
        "$HDF5_BUILD_SCRIPT" "$(file_sha256 "$HDF5_BUILD_SCRIPT")" \
        "$DISK_HDF5_PATH" "$(file_sha256 "$DISK_HDF5_PATH")" \
        "$HDF5_ATLAS_W" "$HDF5_ATLAS_H" "$HDF5_R_MIN" "$HDF5_R_MAX" "$HDF5_R_WARP" \
        "$DISK_HDF5_R_KEY" "$DISK_HDF5_PHI_KEY" "$DISK_HDF5_RHO_KEY" "$DISK_HDF5_TEMP_KEY" \
        "$DISK_HDF5_VR_KEY" "$DISK_HDF5_VPHI_KEY")"
      DISK_HDF5_OUT="$CACHE_ROOT/mri_shearing_box_${MRI_ATLAS_CACHE_KEY}.bin"
      MRI_ATLAS_CACHE=1
    else
      TEMP_HDF5_ATLAS="$(mktemp /tmp/blackhole_hdf5_atlas.XXXXXX).bin"
      DISK_HDF5_OUT="$TEMP_HDF5_ATLAS"
    fi
  fi

  HDF5_CMD=(
    "$PYTHON_BIN" "$HDF5_BUILD_SCRIPT"
    --input "$DISK_HDF5_PATH"
    --output "$DISK_HDF5_OUT"
    --width "$HDF5_ATLAS_W"
    --height "$HDF5_ATLAS_H"
    --r-min "$HDF5_R_MIN"
    --r-max "$HDF5_R_MAX"
    --r-warp "$HDF5_R_WARP"
  )
  if [[ "$MRI_SOURCE_CONTRACT" -ne 1 ]]; then
    HDF5_CMD+=(--atlas-mode "$DISK_HDF5_ATLAS_MODE")
  fi
  if [[ -n "$DISK_HDF5_NEXT_PATH" && "$MRI_SOURCE_CONTRACT" -eq 1 ]]; then
    echo "error: mri-shearing-box-disk-v1 Phase A accepts one static snapshot; --disk-hdf5-next is reserved for the validated snapshot-stack phase." >&2
    exit 2
  elif [[ -n "$DISK_HDF5_NEXT_PATH" ]]; then
    HDF5_CMD+=(--input-next "$DISK_HDF5_NEXT_PATH")
  fi
  if [[ -n "$DISK_HDF5_TIME_BLEND" ]]; then
    HDF5_CMD+=(--time-blend "$DISK_HDF5_TIME_BLEND")
  fi
  if [[ -n "$DISK_HDF5_R_TO_RS" && "$MRI_SOURCE_CONTRACT" -ne 1 ]]; then
    HDF5_CMD+=(--r-to-rs "$DISK_HDF5_R_TO_RS")
  fi
  if [[ -n "$DISK_HDF5_KEPLER_GM" && "$MRI_SOURCE_CONTRACT" -ne 1 ]]; then
    HDF5_CMD+=(--kepler-gm "$DISK_HDF5_KEPLER_GM")
  fi
  if [[ -n "$DISK_HDF5_R_KEY" ]]; then
    HDF5_CMD+=(--r-key "$DISK_HDF5_R_KEY")
  fi
  if [[ -n "$DISK_HDF5_THETA_KEY" ]]; then
    HDF5_CMD+=(--theta-key "$DISK_HDF5_THETA_KEY")
  fi
  if [[ -n "$DISK_HDF5_PHI_KEY" ]]; then
    HDF5_CMD+=(--phi-key "$DISK_HDF5_PHI_KEY")
  fi
  if [[ -n "$DISK_HDF5_RHO_KEY" ]]; then
    HDF5_CMD+=(--rho-key "$DISK_HDF5_RHO_KEY")
  fi
  if [[ -n "$DISK_HDF5_TEMP_KEY" ]]; then
    HDF5_CMD+=(--temp-key "$DISK_HDF5_TEMP_KEY")
  fi
  if [[ -n "$DISK_HDF5_VR_KEY" ]]; then
    HDF5_CMD+=(--vr-key "$DISK_HDF5_VR_KEY")
  fi
  if [[ -n "$DISK_HDF5_VPHI_KEY" ]]; then
    HDF5_CMD+=(--vphi-key "$DISK_HDF5_VPHI_KEY")
  fi
  if [[ -n "$DISK_HDF5_BR_KEY" ]]; then
    HDF5_CMD+=(--br-key "$DISK_HDF5_BR_KEY")
  fi
  if [[ -n "$DISK_HDF5_BZ_KEY" ]]; then
    HDF5_CMD+=(--btheta-key "$DISK_HDF5_BZ_KEY")
  fi
  if [[ -n "$DISK_HDF5_BPHI_KEY" ]]; then
    HDF5_CMD+=(--bphi-key "$DISK_HDF5_BPHI_KEY")
  fi
  if [[ -n "$DISK_HDF5_PHOTOSPHERE_H_OVER_R" ]]; then
    HDF5_CMD+=(--photosphere-h-over-r "$DISK_HDF5_PHOTOSPHERE_H_OVER_R")
  fi
  if [[ -n "$DISK_HDF5_PHOTOSPHERE_CONTRAST" ]]; then
    HDF5_CMD+=(--photosphere-contrast "$DISK_HDF5_PHOTOSPHERE_CONTRAST")
  fi
  if [[ -n "$DISK_HDF5_PHOTOSPHERE_MAX_RATIO" ]]; then
    HDF5_CMD+=(--photosphere-max-ratio "$DISK_HDF5_PHOTOSPHERE_MAX_RATIO")
  fi
  if [[ -n "$DISK_HDF5_PHOTOSPHERE_VELOCITY_SOURCE" ]]; then
    HDF5_CMD+=(--photosphere-velocity-source "$DISK_HDF5_PHOTOSPHERE_VELOCITY_SOURCE")
  fi
  if [[ -n "$DISK_HDF5_PHOTOSPHERE_CORONA_MIX" ]]; then
    HDF5_CMD+=(--photosphere-corona-mix "$DISK_HDF5_PHOTOSPHERE_CORONA_MIX")
  fi
  if [[ -n "$DISK_HDF5_PHOTOSPHERE_CORONA_H_OVER_R" ]]; then
    HDF5_CMD+=(--photosphere-corona-h-over-r "$DISK_HDF5_PHOTOSPHERE_CORONA_H_OVER_R")
  fi
  if [[ -n "$DISK_HDF5_THETA_INDEX" ]]; then
    HDF5_CMD+=(--theta-index "$DISK_HDF5_THETA_INDEX")
  fi
  if [[ "$DISK_HDF5_THETA_AVERAGE" -eq 1 ]]; then
    HDF5_CMD+=(--theta-average)
  fi
  if [[ "$DISK_HDF5_DENSITY_LOG" -eq 1 ]]; then
    HDF5_CMD+=(--density-log)
  fi
  if [[ "$DISK_HDF5_TEMP_IS_SCALE" -eq 1 ]]; then
    HDF5_CMD+=(--temp-is-scale)
  fi
  if [[ "$DISK_HDF5_VR_IS_RATIO" -eq 1 ]]; then
    HDF5_CMD+=(--vr-is-ratio)
  fi
  if [[ "$DISK_HDF5_VPHI_IS_SCALE" -eq 1 ]]; then
    HDF5_CMD+=(--vphi-is-scale)
  fi
  if [[ -n "$DISK_HDF5_DENSITY_P_LO" ]]; then
    HDF5_CMD+=(--density-p-lo "$DISK_HDF5_DENSITY_P_LO")
  fi
  if [[ -n "$DISK_HDF5_DENSITY_P_HI" ]]; then
    HDF5_CMD+=(--density-p-hi "$DISK_HDF5_DENSITY_P_HI")
  fi

  log_section "Preprocess - HDF5"
  log_item "input" "$DISK_HDF5_PATH"
  if [[ -n "$DISK_HDF5_NEXT_PATH" ]]; then
    log_item "input_next" "$DISK_HDF5_NEXT_PATH"
    log_item "time_blend" "${DISK_HDF5_TIME_BLEND:-0.0}"
  fi
  log_item "preset" "$DISK_HDF5_PRESET"
  log_item "atlas_mode" "$DISK_HDF5_ATLAS_MODE"
  log_item "atlas_out" "$DISK_HDF5_OUT"
  if [[ -n "$DISK_HDF5_R_KEY" || -n "$DISK_HDF5_PHI_KEY" || -n "$DISK_HDF5_RHO_KEY" || -n "$DISK_HDF5_TEMP_KEY" || -n "$DISK_HDF5_VR_KEY" || -n "$DISK_HDF5_VPHI_KEY" ]]; then
    log_item "keys" "r=${DISK_HDF5_R_KEY:-auto},phi=${DISK_HDF5_PHI_KEY:-auto},rho=${DISK_HDF5_RHO_KEY:-auto},temp=${DISK_HDF5_TEMP_KEY:-auto},vr=${DISK_HDF5_VR_KEY:-auto},vphi=${DISK_HDF5_VPHI_KEY:-auto}"
  fi
  if [[ "$MRI_ATLAS_CACHE" -eq 1 ]]; then
    if [[ -f "$DISK_HDF5_OUT" && -f "${DISK_HDF5_OUT}.json" ]] && validate_mri_atlas_artifact "$DISK_HDF5_OUT"; then
      log_item "cache" "hit"
    else
      log_item "cache" "miss"
      # Only the readiness sentinel may be invalidated before locking.  The
      # binary/sidecar pair is revalidated, cleaned, rebuilt, and validated
      # together inside rebuild_mri_atlas_pair_locked.
      rm -f "${DISK_HDF5_OUT}.ready"
      run_cached_build \
        "${DISK_HDF5_OUT}.ready" \
        rebuild_mri_atlas_pair_locked \
        "$DISK_HDF5_OUT" \
        "${HDF5_CMD[@]}"
    fi
  else
    "${HDF5_CMD[@]}"
  fi
  if [[ ! -f "$DISK_HDF5_OUT" ]]; then
    echo "error: HDF5 bridge did not produce atlas: $DISK_HDF5_OUT" >&2
    exit 2
  fi
  if [[ "$DISK_ATLAS_SET" -eq 1 && "$DISK_ATLAS_VALUE" != "$DISK_HDF5_OUT" ]]; then
    echo "warn: --disk-hdf5 overrides existing --disk-atlas ($DISK_ATLAS_VALUE -> $DISK_HDF5_OUT)" >&2
  fi
  SWIFT_ARGS+=(--disk-atlas "$DISK_HDF5_OUT")
  DISK_ATLAS_SET=1
  DISK_ATLAS_VALUE="$DISK_HDF5_OUT"
fi

# A data-backed source must never fall through to the generic atlas
# auto-discovery path: doing so could silently relabel a procedural atlas as MRI.
if [[ "$MRI_SOURCE_CONTRACT" -eq 1 ]]; then
  if [[ "$DISK_ATLAS_SET" -eq 0 || -z "$DISK_ATLAS_VALUE" ]]; then
    echo "error: no real MRI shearing-box source was found." >&2
    echo "hint: place a .h5/.hdf5/.athdf snapshot under data/mri, set BH_MRI_SHEARING_BOX_HDF5, or pass --disk-hdf5." >&2
    echo "hint: prepared atlases are auto-reused from data/mri or $CACHE_ROOT." >&2
    exit 2
  fi
  MRI_ATLAS_META="${DISK_ATLAS_VALUE}.json"
  if [[ ! -f "$MRI_ATLAS_META" ]]; then
    echo "error: MRI atlas metadata missing: $MRI_ATLAS_META" >&2
    echo "hint: build it with Blackhole/scripts/build_shearing_box_atlas.py." >&2
    exit 2
  fi
  if ! validate_mri_atlas_artifact "$DISK_ATLAS_VALUE"; then
    echo "error: MRI atlas failed schema-v3/hash/provenance validation: $DISK_ATLAS_VALUE" >&2
    exit 2
  fi
fi

# Atlas auto-discovery: when atlas is requested but path is omitted.
if [[ "$is_precision_mode" -eq 1 || "$is_grmhd_mode" -eq 1 ]]; then
  if [[ "$DISK_MODEL_VALUE" == "atlas" || "$DISK_ATLAS_SET" -eq 1 ]]; then
    echo "warn: precision/grmhd mode renders with flow disk model; atlas inputs are ignored at render stage." >&2
  fi
elif [[ "$DISK_ATLAS_SET" -eq 0 ]]; then
  case "$DISK_MODEL_VALUE" in
    atlas)
      AUTO_ATLAS_CANDIDATES=()
      if [[ -n "${BH_DISK_ATLAS:-}" ]]; then
        AUTO_ATLAS_CANDIDATES+=("$BH_DISK_ATLAS")
      fi
      AUTO_ATLAS_CANDIDATES+=(
        "$ROOT_DIR/disk_atlas.bin"
        "/tmp/stage3_ab/disk_atlas.bin"
      )
      AUTO_ATLAS_FOUND=""
      for p in "${AUTO_ATLAS_CANDIDATES[@]}"; do
        if [[ -n "$p" && -f "$p" ]]; then
          AUTO_ATLAS_FOUND="$p"
          break
        fi
      done
      if [[ -n "$AUTO_ATLAS_FOUND" ]]; then
        SWIFT_ARGS+=(--disk-atlas "$AUTO_ATLAS_FOUND")
        DISK_ATLAS_SET=1
        DISK_ATLAS_VALUE="$AUTO_ATLAS_FOUND"
        echo "info: auto-selected atlas: $AUTO_ATLAS_FOUND" >&2
      elif [[ "$DISK_MODEL_VALUE" == "atlas" ]]; then
        echo "error: --disk-model atlas requested but no --disk-atlas provided and no auto atlas found." >&2
        echo "hint: set BH_DISK_ATLAS or place atlas at $ROOT_DIR/disk_atlas.bin" >&2
        exit 2
      fi
      ;;
  esac
fi

# Canonical runtime routing: compose stays on GPU and intermediate buffering is automatic.
PIPELINE_MODE="gpu-only"
COMPOSE_BACKEND="gpu"
MATCH_CPU=0
GPU_FULL_COMPOSE=1
GPU_STREAM_LINEAR32=0

if [[ -n "$STOKES_OUT" && "$COLLISIONS_MODE" != "debug" ]]; then
  echo "info: enabling --debug for Stokes diagnostics output." >&2
  COLLISIONS_MODE="debug"
  MODE="debug"
fi

if [[ "$COLLISIONS_OUT_EXPLICIT" -eq 1 && "$COLLISIONS_MODE" != "debug" ]]; then
  echo "info: enabling --debug because --collisions-out was requested." >&2
  COLLISIONS_MODE="debug"
  MODE="debug"
fi

if [[ -n "$STOKES_INTENSITY_MODEL" ]]; then
  case "$STOKES_INTENSITY_MODEL" in
    bolometric|monochromatic)
      ;;
    *)
      echo "error: --stokes-intensity-model must be one of bolometric, monochromatic" >&2
      exit 2
      ;;
  esac
fi

if [[ -n "$STOKES_NU_OBS_HZ" ]]; then
  if ! awk -v x="$STOKES_NU_OBS_HZ" 'BEGIN { exit !(x > 0.0) }'; then
    echo "error: --stokes-nu-obs-hz must be > 0" >&2
    exit 2
  fi
fi

case "$COLLISIONS_MODE" in
  debug)
    COLLISIONS_POLICY="keep"
    GPU_FULL_COMPOSE=1
    GPU_STREAM_LINEAR32=0
    ;;
  auto)
    COLLISIONS_POLICY="temp"
    GPU_FULL_COMPOSE=1
    GPU_STREAM_LINEAR32=0
    ;;
  *)
    echo "error: internal invalid collisions mode: $COLLISIONS_MODE" >&2
    exit 2
    ;;
esac

if [[ "$HDR_INTERMEDIATE_REQUESTED" -eq 1 ]]; then
  COLLISIONS_POLICY="temp"
  COLLISIONS_MODE="auto"
  GPU_FULL_COMPOSE=0
  GPU_STREAM_LINEAR32=1
fi

if [[ "$SCIENTIFIC_MASTER_REQUESTED" -eq 1 && "$PRESENTATION_MODE_EXPLICIT" -eq 0 ]]; then
  PRESENTATION_MODE_VALUE="scientific"
elif [[ "$SCIENTIFIC_MASTER_REQUESTED" -eq 1 && "$PRESENTATION_MODE_VALUE" != "scientific" && "$PRESENTATION_MODE_VALUE" != "science" && "$PRESENTATION_MODE_VALUE" != "master" ]]; then
  echo "warn: --scientific-master-out was requested with --presentation-mode $PRESENTATION_MODE_VALUE; HDR output will follow the explicit presentation mode." >&2
fi
force_scientific_presentation_look_if_needed
warn_scientific_source_claim_boundary
if [[ -n "$PRESENTATION_MODE_VALUE" ]]; then
  SWIFT_ARGS+=(--presentation-mode "$PRESENTATION_MODE_VALUE")
fi

if [[ "$DISK_VOLUME_SET" -eq 1 ]]; then
  SWIFT_ARGS+=(--disk-volume "$DISK_VOLUME_VALUE")
fi
if [[ "$DISK_VOL0_SET" -eq 1 ]]; then
  SWIFT_ARGS+=(--disk-vol0 "$DISK_VOL0_VALUE")
fi
if [[ "$DISK_VOL1_SET" -eq 1 ]]; then
  SWIFT_ARGS+=(--disk-vol1 "$DISK_VOL1_VALUE")
fi
if [[ "$DISK_META_SET" -eq 1 ]]; then
  SWIFT_ARGS+=(--disk-meta "$DISK_META_VALUE")
fi
if [[ -n "$DISK_VOLUME_R_OVERRIDE" ]]; then
  SWIFT_ARGS+=(--disk-volume-r "$DISK_VOLUME_R_OVERRIDE")
fi
if [[ -n "$DISK_VOLUME_PHI_OVERRIDE" ]]; then
  SWIFT_ARGS+=(--disk-volume-phi "$DISK_VOLUME_PHI_OVERRIDE")
fi
if [[ -n "$DISK_VOLUME_Z_OVERRIDE" ]]; then
  SWIFT_ARGS+=(--disk-volume-z "$DISK_VOLUME_Z_OVERRIDE")
fi
if [[ -n "$DISK_VOLUME_TAU_SCALE" ]]; then
  SWIFT_ARGS+=(--disk-volume-tau-scale "$DISK_VOLUME_TAU_SCALE")
fi
if [[ -n "$DISK_GRMHD_DEBUG" ]]; then
  SWIFT_ARGS+=(--disk-grmhd-debug "$DISK_GRMHD_DEBUG")
fi

if [[ -n "$CAMERA_RAW_OUT" ]]; then
  case "$(printf '%s' "$PRESENTATION_MODE_VALUE" | tr '[:upper:]' '[:lower:]')" in
    camera-raw|camera_raw|raw|raw-like|rawlike)
      ;;
    *)
      echo "error: --camera-raw-out requires --presentation camera-raw" >&2
      exit 2
      ;;
  esac
  case "$CAMERA_RAW_FORMAT" in
    bayer-rggb-f32|bayer-rggb-u16)
      ;;
    *)
      echo "error: --camera-raw-format must be one of bayer-rggb-f32, bayer-rggb-u16" >&2
      exit 2
      ;;
  esac
  if [[ -z "$LINEAR32_OUT" ]]; then
    LINEAR32_OUT="${CAMERA_RAW_OUT}.linear32f32"
  fi
  GPU_STREAM_LINEAR32=1
fi

if [[ "$WIDTH_SET" -eq 1 ]]; then
  if ! [[ "$WIDTH_VALUE" =~ ^[0-9]+$ ]] || [[ "$WIDTH_VALUE" -le 0 ]]; then
    echo "error: --width must be a positive integer" >&2
    exit 2
  fi
  TARGET_WIDTH="$WIDTH_VALUE"
else
  TARGET_WIDTH=1200
fi

if [[ "$HEIGHT_SET" -eq 1 ]]; then
  if ! [[ "$HEIGHT_VALUE" =~ ^[0-9]+$ ]] || [[ "$HEIGHT_VALUE" -le 0 ]]; then
    echo "error: --height must be a positive integer" >&2
    exit 2
  fi
  TARGET_HEIGHT="$HEIGHT_VALUE"
else
  TARGET_HEIGHT=1200
fi

RENDER_WIDTH=$((TARGET_WIDTH * SSAA))
RENDER_HEIGHT=$((TARGET_HEIGHT * SSAA))
SWIFT_ARGS+=(--width "$RENDER_WIDTH" --height "$RENDER_HEIGHT")
PY_ARGS+=(--width "$RENDER_WIDTH" --height "$RENDER_HEIGHT")
if [[ "$SSAA" -gt 1 ]]; then
  PY_ARGS+=(--downsample "$SSAA")
fi
if [[ "$COMPOSE_BACKEND" == "gpu" && "$SSAA" -gt 1 ]]; then
  SWIFT_ARGS+=(--downsample "$SSAA")
fi
if [[ -z "$TILE_SIZE_VALUE" ]]; then
  AUTO_TILE_COLLISION_BYTES=$((RENDER_WIDTH * RENDER_HEIGHT * 64))
  if (( AUTO_TILE_COLLISION_BYTES >= 192 * 1024 * 1024 )); then
    TILE_SIZE_VALUE=1024
    TILE_SIZE_EXPLICIT=1
  fi
fi

AUTO_TILE_COLLISION_BYTES=$((RENDER_WIDTH * RENDER_HEIGHT * 64))
if [[ "$GPU_STREAM_LINEAR32" -eq 0 && "$COLLISIONS_MODE" == "auto" && "$COLLISIONS_OUT_EXPLICIT" -eq 0 && -z "$STOKES_OUT" ]]; then
  AUTO_HDR_INTERMEDIATE_REASON=""
  case "$DISK_MODEL_VALUE" in
    perlin|perlin-ec7|perlin-legacy|legacy-ec7|ec7|legacy-feb24|legacy-raw|legacy-raw-perlin|raw-perlin|feb24|legacy-582|legacy-ea08066|legacy-f552|perlin-classic|perlin-f552|flow-f552|cloud-f552|procedural-f552|f552|legacy-periodic-thin|periodic-thin|legacy-936|legacy-cinema-thin)
      AUTO_HDR_INTERMEDIATE_REASON="large perlin-family render"
      ;;
  esac
  if [[ "$DISK_PHYSICS_MODE_VALUE" == "thick" ]]; then
    if [[ -n "$AUTO_HDR_INTERMEDIATE_REASON" ]]; then
      AUTO_HDR_INTERMEDIATE_REASON="large perlin-family/thick render"
    else
      AUTO_HDR_INTERMEDIATE_REASON="large thick render"
    fi
  fi
  if [[ -n "$AUTO_HDR_INTERMEDIATE_REASON" ]] && (( AUTO_TILE_COLLISION_BYTES >= 192 * 1024 * 1024 )); then
    GPU_FULL_COMPOSE=0
    GPU_STREAM_LINEAR32=1
    HDR_INTERMEDIATE_AUTO=1
  fi
fi

if [[ "$TILE_SIZE_EXPLICIT" -eq 1 && -n "$TILE_SIZE_VALUE" ]]; then
  SWIFT_ARGS+=(--tile-size "$TILE_SIZE_VALUE")
fi
if [[ -n "$TILE_SIZE_VALUE" ]]; then
  TILE_INFO="$TILE_SIZE_VALUE"
else
  TILE_INFO="full-frame"
fi

if [[ "$COLLISIONS_MODE" == "auto" ]]; then
  PIXELS=$((RENDER_WIDTH * RENDER_HEIGHT))
  COLLISION_BYTES=$((PIXELS * 64))
  NEED_LINEAR=1
  if [[ -n "$EXPOSURE_VALUE" ]]; then
    if awk -v x="$EXPOSURE_VALUE" 'BEGIN { exit !(x > 0) }'; then
      NEED_LINEAR=0
    fi
  fi
  LINEAR_BYTES=$((NEED_LINEAR * PIXELS * 16))
  EST_TOTAL_BYTES=$((COLLISION_BYTES + LINEAR_BYTES))

  PHYS_MEM_BYTES="$(sysctl -n hw.memsize 2>/dev/null || echo 0)"
  if [[ "$PHYS_MEM_BYTES" =~ ^[0-9]+$ ]] && (( PHYS_MEM_BYTES > 0 )); then
    SAFE_BUDGET_BYTES=$((PHYS_MEM_BYTES * 80 / 100))
    if (( EST_TOTAL_BYTES > SAFE_BUDGET_BYTES )); then
      EST_GIB="$(to_gib "$EST_TOTAL_BYTES")"
      MEM_GIB="$(to_gib "$PHYS_MEM_BYTES")"
      echo "info: wrapper estimated ${EST_GIB} GiB working set on a ${MEM_GIB} GiB machine; keeping GPU compose and delegating memory fallback to the Swift/Metal runtime." >&2
    fi
  fi
fi

IMAGE_BASE="$IMAGE_OUT"
if [[ "$IMAGE_BASE" == *.* ]]; then
  IMAGE_BASE="${IMAGE_BASE%.*}"
fi
if [[ "$COLLISIONS_OUT_EXPLICIT" -eq 0 && "$COLLISIONS_POLICY" == "keep" ]]; then
  COLLISIONS_OUT="${IMAGE_BASE}.collisions.bin"
fi

TEMP_COLLISIONS=""
if [[ "$COLLISIONS_POLICY" == "temp" && "$COLLISIONS_OUT_EXPLICIT" -eq 0 ]]; then
  # Even discard-mode uses a unique temporary path so no stale fixed /tmp file remains.
  TEMP_COLLISIONS="$(mktemp /tmp/blackhole_discard.XXXXXX)"
  COLLISIONS_OUT="$TEMP_COLLISIONS"
fi

if [[ "$GPU_STREAM_LINEAR32" -eq 1 ]]; then
  if [[ -z "$LINEAR32_OUT" ]]; then
    LINEAR32_OUT="${COLLISIONS_OUT}.linear32f32"
  fi
  SWIFT_ARGS+=(--hdr-intermediate --hdr-out "$LINEAR32_OUT")
  if [[ "$HDR_INTERMEDIATE_AUTO" -eq 1 ]]; then
    echo "info: auto-selected --hdr-intermediate for ${AUTO_HDR_INTERMEDIATE_REASON:-large render} to reduce collision64 memory pressure." >&2
  fi
fi

# Final source-admission gate: all defaults, bridges, cache resolution, and
# output-mode rewrites have now finished mutating SWIFT_ARGS. No later stage may
# turn an MRI-labelled invocation into a procedural/volume source.
validate_mri_source_contract

ensure_parent_dir "$IMAGE_OUT"
ensure_parent_dir "$COLLISIONS_OUT"
if [[ -n "$LINEAR32_OUT" ]]; then
  ensure_parent_dir "$LINEAR32_OUT"
fi
if [[ -n "$CAMERA_RAW_OUT" ]]; then
  ensure_parent_dir "$CAMERA_RAW_OUT"
fi

log_section "Pipeline"
log_item "metric" "$METRIC_VALUE"
if [[ "$SOURCE_MODEL_SET" -eq 1 ]]; then
  log_item "source_model" "$SOURCE_MODEL_VALUE"
fi
if [[ "$SOURCE_QUALITY_SET" -eq 1 ]]; then
  log_item "quality" "$SOURCE_QUALITY_VALUE"
fi
if [[ "$SCIENCE_REGIME_SET" -eq 1 ]]; then
  log_item "science_regime" "$SCIENCE_REGIME_VALUE"
fi
if [[ -n "$PRESENTATION_MODE_VALUE" ]]; then
  log_item "presentation_mode" "$PRESENTATION_MODE_VALUE"
fi
if [[ -n "$LOOK_VALUE" ]]; then
  log_item "look" "$LOOK_VALUE"
fi
if [[ "$MATCH_CPU" -eq 0 ]]; then
  PIPELINE_MODE_LABEL="gpu-only"
else
  PIPELINE_MODE_LABEL="cpu-mixed"
fi
log_item "pipeline_mode" "$PIPELINE_MODE_LABEL"
log_item "gpu_strategy" "canonical-gpu-compose"
if [[ "$GPU_STREAM_LINEAR32" -eq 1 ]]; then
  log_item "hdr_intermediate" "$LINEAR32_OUT"
fi
if [[ -n "$CAMERA_RAW_OUT" ]]; then
  log_item "camera_raw_out" "$CAMERA_RAW_OUT"
fi
log_item "debug_outputs" "$([[ "$COLLISIONS_MODE" == "debug" ]] && printf 'on' || printf 'off')"
log_item "ssaa" "$SSAA"
log_item "output_size" "${TARGET_WIDTH}x${TARGET_HEIGHT}"
log_item "render_size" "${RENDER_WIDTH}x${RENDER_HEIGHT}"
log_item "tile_size" "$TILE_INFO"
log_item "eta_output" "$ETA_RELAY"
log_item "eta_history" "$ETA_HISTORY"
if [[ -n "$DISK_HDF5_PATH" && "$USE_HDF5_FLOW_BRIDGE" -eq 0 && "$is_grmhd_mode" -eq 0 ]]; then
  if [[ "${MRI_ATLAS_CACHE:-0}" -eq 1 ]]; then
    log_item "hdf5_atlas" "$DISK_HDF5_OUT (cached)"
  elif [[ "$DISK_HDF5_OUT_EXPLICIT" -eq 1 ]]; then
    log_item "hdf5_atlas" "$DISK_HDF5_OUT"
  else
    log_item "hdf5_atlas" "$DISK_HDF5_OUT (temporary)"
  fi
fi
if [[ "$USE_HDF5_FLOW_BRIDGE" -eq 1 ]]; then
  log_item "hdf5_flow" "$TEMP_HDF5_FLOW_PROFILE (temporary)"
fi
if [[ "$DISK_IC_ENABLE" -eq 1 ]]; then
  if [[ -n "$TEMP_HDF5_IC_MAIN" || -n "$TEMP_HDF5_IC_VOLUME" ]]; then
    log_item "hdf5_ic" "seed=${DISK_IC_SEED_VAL},amp=${DISK_IC_AMP_VAL},scale=${DISK_IC_SCALE_VAL} (applied)"
  else
    log_item "hdf5_ic" "seed=${DISK_IC_SEED_VAL},amp=${DISK_IC_AMP_VAL},scale=${DISK_IC_SCALE_VAL} (skipped)"
  fi
fi
if [[ "$DISK_VOLUME_SET" -eq 1 ]]; then
  if [[ -n "$TEMP_HDF5_VOLUME" ]]; then
    log_item "disk_volume" "$DISK_VOLUME_VALUE (temporary)"
  else
    log_item "disk_volume" "$DISK_VOLUME_VALUE"
  fi
fi
if [[ "$DISK_VOL0_SET" -eq 1 || "$DISK_VOL1_SET" -eq 1 ]]; then
  log_item "disk_vol0" "${DISK_VOL0_VALUE:-unset}"
  log_item "disk_vol1" "${DISK_VOL1_VALUE:-unset}"
  if [[ "$DISK_META_SET" -eq 1 ]]; then
    log_item "disk_meta" "${DISK_META_VALUE}"
  fi
fi
if [[ -n "$DISK_GRMHD_DEBUG" ]]; then
  log_item "disk_grmhd_debug" "$DISK_GRMHD_DEBUG"
fi
if [[ "$DISK_HDF5_SAMPLE" -eq 1 ]]; then
  if [[ "$DISK_HDF5_SAMPLE_OUT_EXPLICIT" -eq 1 ]]; then
    log_item "hdf5_sample" "$DISK_HDF5_PATH"
  else
    log_item "hdf5_sample" "$DISK_HDF5_PATH (temporary)"
  fi
fi
if [[ "$DISK_PLUTO_MODE" -eq 1 ]]; then
  log_item "pluto_hdf5" "$DISK_HDF5_PATH"
fi
if [[ "$COLLISIONS_MODE" == "debug" || "$COLLISIONS_OUT_EXPLICIT" -eq 1 ]]; then
  log_item "collisions_out" "$COLLISIONS_OUT"
fi
log_item "image_out" "$IMAGE_OUT"
if [[ -n "$VERIFY_REF" ]]; then
  log_item "verify_ref" "$VERIFY_REF"
  if [[ -n "$VERIFY_OUT" ]]; then
    log_item "verify_out" "$VERIFY_OUT"
  fi
fi
if [[ -n "$STOKES_OUT" ]]; then
  log_item "stokes_out" "$STOKES_OUT"
  if [[ -n "$STOKES_PNG" ]]; then
    log_item "stokes_png" "$STOKES_PNG"
  fi
  if [[ -n "$STOKES_INTENSITY_MODEL" ]]; then
    log_item "stokes_model" "$STOKES_INTENSITY_MODEL"
  fi
  if [[ -n "$STOKES_NU_OBS_HZ" ]]; then
    log_item "stokes_nu_hz" "$STOKES_NU_OBS_HZ"
  fi
fi

if [[ -n "$MAX_STEPS_VALUE" ]]; then
  ETA_MAX_STEPS="$MAX_STEPS_VALUE"
else
  case "$(printf '%s' "$PRESENTATION_MODE_VALUE" | tr '[:upper:]' '[:lower:]')" in
    scientific|science|master|camera-raw|camera_raw|raw|raw-like|rawlike)
      ETA_MAX_STEPS=3200
      ;;
    *)
      case "${PRESET_VALUE:-balanced}" in
        eht) ETA_MAX_STEPS=2000 ;;
        *) ETA_MAX_STEPS=1600 ;;
      esac
      ;;
  esac
fi

if [[ -n "$KERR_SUBSTEPS_VALUE" ]]; then
  ETA_KERR_SUBSTEPS="$KERR_SUBSTEPS_VALUE"
else
  ETA_KERR_SUBSTEPS=4
fi

if [[ "$NO_BUILD" -eq 0 ]]; then
  log_section "Build"
  # Metal's generated dependency graph and the Xcode target's declared input
  # file list own incremental rebuild invalidation.  Do not `touch` tracked
  # aggregate sources here: a build command must never mutate repository input
  # mtimes, because doing so invalidates otherwise current frozen products and
  # makes a validator alter the state it is meant to observe.
  xcodebuild \
    -project "$PROJECT_PATH" \
    -scheme "$SCHEME" \
    -configuration "$CONFIGURATION" \
    -derivedDataPath "$DERIVED_DATA_PATH" \
    build >/dev/null
  log_item "status" "completed"
  # Compile the common variants' pipelines in the background once per new
  # metallib (no-op when already done for this metallib). BH_PREWARM=0 skips.
  if [[ "${BH_PREWARM:-1}" != "0" ]]; then
    if prewarm_log="$("$SCRIPT_DIR/prewarm_pipelines.sh" --background 2>/dev/null)" \
        && [[ -n "$prewarm_log" ]]; then
      log_item "prewarm" "background, log $prewarm_log"
    fi
  fi
else
  log_section "Build"
  log_item "status" "skipped (--no-build)"
  if [[ "$SCIENCE_CERTIFICATION_VALUE" == "paper-grade" ]]; then
    BIN_PATH="$SCIENCE_CERTIFIED_BIN_PATH"
  elif ! BIN_PATH="$(resolve_no_build_binary_path)"; then
    echo "current cached renderer product triplet not found (Blackhole + default.metallib + renderer_product_pair_v1.json)" >&2
    exit 1
  fi
fi

BIN_PATH="$(canonical_renderer_path "$BIN_PATH")"
if ! is_complete_renderer_product_pair "$BIN_PATH"; then
  echo "renderer product triplet is missing, stale, or content-mismatched: $BIN_PATH" >&2
  exit 1
fi
METALLIB_PATH="$(dirname "$BIN_PATH")/default.metallib"

# The pipeline owns an exact adjacent product triplet. Never let an inherited
# environment silently replace the GPU bytes after that triplet was accepted.
unset BH_METALLIB_PATH

log_item "binary" "$BIN_PATH"
log_item "metal_math" "$METAL_MATH_MODE_LABEL ($CONFIGURATION)"

RUNNER=("$BIN_PATH")
if [[ -n "${BH_FORCE_ARCH:-}" ]]; then
  RUNNER=(/usr/bin/arch "-$BH_FORCE_ARCH" "$BIN_PATH")
  echo "binary runner arch: $BH_FORCE_ARCH"
fi

GPU_COMPOSE_ARGS=(--image-out "$IMAGE_OUT")
if [[ "$COLLISIONS_MODE" == "debug" || "$COLLISIONS_OUT_EXPLICIT" -eq 1 ]]; then
  GPU_COMPOSE_ARGS+=(--debug)
fi
if ((${#SWIFT_ARGS[@]})); then
  SWIFT_CMD=("${RUNNER[@]}" --output "$COLLISIONS_OUT" "${GPU_COMPOSE_ARGS[@]}" "${SWIFT_ARGS[@]}")
else
  SWIFT_CMD=("${RUNNER[@]}" --output "$COLLISIONS_OUT" "${GPU_COMPOSE_ARGS[@]}")
fi

# Emit the fully-translated binary command (one argument per line) to the file
# named by BH_PRINT_CMD and exit, without rendering. The GUI uses this to launch
# the binary directly in --serve (persistent warm) mode while reusing all of
# this script's argument mapping.
if [[ -n "${BH_PRINT_CMD:-}" ]]; then
  : > "$BH_PRINT_CMD"
  for cmd_arg in "${SWIFT_CMD[@]}"; do
    printf '%s\n' "$cmd_arg" >> "$BH_PRINT_CMD"
  done
  exit 0
fi

ETA_VARIANT_SWIFT="swift-gpu-compose"
ETA_VARIANT_PY="python-compose"

log_section "Stage 1/1 - Swift"
if [[ -f "$ETA_SCRIPT" ]]; then
  "$PYTHON_BIN" "$ETA_SCRIPT" \
    --history "$ETA_HISTORY" \
    --stage swift \
    --variant "$ETA_VARIANT_SWIFT" \
    --metric "$METRIC_VALUE" \
    --width "$RENDER_WIDTH" \
    --height "$RENDER_HEIGHT" \
    --max-steps "$ETA_MAX_STEPS" \
    --kerr-substeps "$ETA_KERR_SUBSTEPS" \
    --ssaa "$SSAA" \
    --relay-output "$ETA_RELAY" \
    --cmd "${SWIFT_CMD[@]}"
else
  "${SWIFT_CMD[@]}"
fi

if [[ "$COMPOSE_BACKEND" == "python" || ( "$COMPOSE_BACKEND" == "gpu" && "$MATCH_CPU" -eq 1 ) ]]; then
  if ((${#PY_ARGS[@]})); then
    PY_CMD=("$PYTHON_BIN" "$ROOT_DIR/Blackhole/render_collisions.py" \
      --input "$COLLISIONS_OUT" \
      --meta "$COLLISIONS_OUT.json" \
      --output "$IMAGE_OUT" \
      "${PY_ARGS[@]}")
  else
    PY_CMD=("$PYTHON_BIN" "$ROOT_DIR/Blackhole/render_collisions.py" \
      --input "$COLLISIONS_OUT" \
      --meta "$COLLISIONS_OUT.json" \
      --output "$IMAGE_OUT")
  fi

  if [[ "$COMPOSE_BACKEND" == "gpu" && "$MATCH_CPU" -eq 1 ]]; then
    log_section "Stage 2/2 - Python"
  else
    log_section "Stage 2/2 - Python"
  fi
  if [[ -f "$ETA_SCRIPT" ]]; then
    "$PYTHON_BIN" "$ETA_SCRIPT" \
      --history "$ETA_HISTORY" \
      --stage python \
      --variant "$ETA_VARIANT_PY" \
      --metric "$METRIC_VALUE" \
      --width "$RENDER_WIDTH" \
      --height "$RENDER_HEIGHT" \
      --spectral-step "$SPECTRAL_STEP_VALUE" \
      --ssaa "$SSAA" \
      --relay-output "$ETA_RELAY" \
      --cmd "${PY_CMD[@]}"
  else
    "${PY_CMD[@]}"
  fi
fi

if [[ "$COMPOSE_BACKEND" == "gpu" && ! -f "$IMAGE_OUT" ]]; then
  echo "error: GPU compose did not produce image: $IMAGE_OUT" >&2
  echo "hint: rebuild the Swift binary with the latest source." >&2
  exit 1
fi

if [[ -n "$VERIFY_REF" ]]; then
  VERIFY_SCRIPT="$SCRIPT_DIR/compare_images.py"
  if [[ ! -f "$VERIFY_SCRIPT" ]]; then
    echo "error: verify script not found: $VERIFY_SCRIPT" >&2
    exit 2
  fi
  if [[ ! -f "$VERIFY_REF" ]]; then
    echo "error: --verify-ref not found: $VERIFY_REF" >&2
    exit 2
  fi

  VERIFY_CMD=(
    "$PYTHON_BIN" "$VERIFY_SCRIPT"
    --candidate "$IMAGE_OUT"
    --reference "$VERIFY_REF"
  )
  if [[ -n "$VERIFY_OUT" ]]; then
    VERIFY_CMD+=(--output-json "$VERIFY_OUT")
  fi
  if [[ -n "$VERIFY_MAX_RMSE" ]]; then
    VERIFY_CMD+=(--max-rmse "$VERIFY_MAX_RMSE")
  fi
  if [[ -n "$VERIFY_MAX_REL_L2" ]]; then
    VERIFY_CMD+=(--max-rel-l2 "$VERIFY_MAX_REL_L2")
  fi
  if [[ -n "$VERIFY_MASK_LUMA" ]]; then
    VERIFY_CMD+=(--mask-luma-threshold "$VERIFY_MASK_LUMA")
  fi

  log_section "Stage - Verify"
  "${VERIFY_CMD[@]}"
fi

if [[ -n "$STOKES_OUT" ]]; then
  STOKES_SCRIPT="$SCRIPT_DIR/compute_stokes_from_collisions.py"
  if [[ ! -f "$STOKES_SCRIPT" ]]; then
    echo "error: stokes script not found: $STOKES_SCRIPT" >&2
    exit 2
  fi
  if [[ ! -f "$COLLISIONS_OUT" || ! -f "$COLLISIONS_OUT.json" ]]; then
    echo "error: Stokes diagnostics require collision outputs (.bin + .json)." >&2
    echo "hint: rerun with --collisions debug (auto-enabled with --stokes-out)." >&2
    exit 2
  fi
  STOKES_CMD=(
    "$PYTHON_BIN" "$STOKES_SCRIPT"
    --input "$COLLISIONS_OUT"
    --meta "$COLLISIONS_OUT.json"
    --output-json "$STOKES_OUT"
  )
  if [[ -n "$STOKES_PNG" ]]; then
    STOKES_CMD+=(--output-png "$STOKES_PNG")
  fi
  if [[ -n "$STOKES_POL_FRAC" ]]; then
    STOKES_CMD+=(--pol-frac "$STOKES_POL_FRAC")
  fi
  if [[ -n "$STOKES_FARADAY" ]]; then
    STOKES_CMD+=(--faraday "$STOKES_FARADAY")
  fi
  if [[ -n "$STOKES_PITCH_DEG" ]]; then
    STOKES_CMD+=(--pitch-deg "$STOKES_PITCH_DEG")
  fi
  if [[ -n "$STOKES_INTENSITY_MODEL" ]]; then
    STOKES_CMD+=(--intensity-model "$STOKES_INTENSITY_MODEL")
  fi
  if [[ -n "$STOKES_NU_OBS_HZ" ]]; then
    STOKES_CMD+=(--nu-obs-hz "$STOKES_NU_OBS_HZ")
  fi
  log_section "Stage - Stokes"
  "${STOKES_CMD[@]}"
fi

if [[ -n "$CAMERA_RAW_OUT" ]]; then
  CAMERA_RAW_SCRIPT="$SCRIPT_DIR/linear32_to_camera_raw.py"
  if [[ ! -f "$CAMERA_RAW_SCRIPT" ]]; then
    echo "error: camera RAW script not found: $CAMERA_RAW_SCRIPT" >&2
    exit 2
  fi
  if [[ ! -f "$LINEAR32_OUT" ]]; then
    echo "error: camera RAW output requires linear32 intermediate: $LINEAR32_OUT" >&2
    exit 2
  fi
  CAMERA_RAW_CMD=(
    "$PYTHON_BIN" "$CAMERA_RAW_SCRIPT"
    --input-linear32 "$LINEAR32_OUT"
    --input-meta "${LINEAR32_OUT}.json"
    --output-raw "$CAMERA_RAW_OUT"
    --width "$RENDER_WIDTH"
    --height "$RENDER_HEIGHT"
    --format "$CAMERA_RAW_FORMAT"
    --cfa "rggb"
  )
  log_section "Stage - Camera RAW"
  "${CAMERA_RAW_CMD[@]}"
fi

log_section "Outputs"
log_item "image" "$IMAGE_OUT"
if [[ -n "$CAMERA_RAW_OUT" ]]; then
  log_item "camera_raw" "$CAMERA_RAW_OUT"
  log_item "camera_raw_meta" "${CAMERA_RAW_OUT}.json"
fi
if [[ -n "$STOKES_OUT" ]]; then
  log_item "stokes" "$STOKES_OUT"
fi
if [[ -n "$STOKES_PNG" ]]; then
  log_item "stokes_png" "$STOKES_PNG"
fi
if [[ "$COLLISIONS_POLICY" == "keep" || "$COLLISIONS_OUT_EXPLICIT" -eq 1 ]]; then
  log_item "collisions" "$COLLISIONS_OUT"
  log_item "meta" "$COLLISIONS_OUT.json"
fi

if [[ -n "$TEMP_COLLISIONS" ]]; then
  rm -f "$TEMP_COLLISIONS" "$TEMP_COLLISIONS.json"
  log_item "cleanup" "temporary collisions removed"
fi

if [[ -n "$TEMP_HDF5_ATLAS" ]]; then
  rm -f "$TEMP_HDF5_ATLAS" "${TEMP_HDF5_ATLAS}.json"
  log_item "cleanup" "temporary HDF5 atlas removed"
fi

if [[ -n "$TEMP_HDF5_SAMPLE" ]]; then
  rm -f "$TEMP_HDF5_SAMPLE"
  log_item "cleanup" "temporary HDF5 sample removed"
fi

if [[ -n "$TEMP_HDF5_FLOW_PROFILE" ]]; then
  rm -f "$TEMP_HDF5_FLOW_PROFILE"
  log_item "cleanup" "temporary HDF5 flow profile removed"
fi

if [[ -n "$TEMP_HDF5_VOLUME" ]]; then
  rm -f "$TEMP_HDF5_VOLUME" "${TEMP_HDF5_VOLUME}.json"
  log_item "cleanup" "temporary HDF5 volume removed"
fi

if [[ -n "$TEMP_HDF5_IC_MAIN" ]]; then
  rm -f "$TEMP_HDF5_IC_MAIN"
  log_item "cleanup" "temporary HDF5 IC (main) removed"
fi

if [[ -n "$TEMP_HDF5_IC_VOLUME" ]]; then
  rm -f "$TEMP_HDF5_IC_VOLUME"
  log_item "cleanup" "temporary HDF5 IC (volume) removed"
fi
