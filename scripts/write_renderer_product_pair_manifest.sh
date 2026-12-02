#!/bin/sh

# Bind the final host executable and its executable-adjacent Metal library into
# one fail-closed product.  This script is an Xcode target build phase whose
# declared inputs depend on the link and metallib tasks; it deliberately runs
# after both artifacts exist.
#
# Blackhole is an executable-tool target and intentionally sets
# CODE_SIGNING_ALLOWED=NO. Xcode's target CodeSign task runs after all target run
# scripts, so an explicit CODE_SIGNING_ALLOWED=YES override would mutate the
# executable after this manifest is published. Such a product is unsupported
# and the runtime verifier will reject it closed on the executable hash.

set -eu

manifest_name="renderer_product_pair_v1.json"
product_dir="${TARGET_BUILD_DIR:?TARGET_BUILD_DIR is required}"
executable_name="${EXECUTABLE_NAME:?EXECUTABLE_NAME is required}"
executable_path="${product_dir}/${EXECUTABLE_PATH:?EXECUTABLE_PATH is required}"
metallib_name="default.metallib"
metallib_path="${product_dir}/${metallib_name}"
manifest_path="${product_dir}/${manifest_name}"

if [ ! -f "${executable_path}" ] || [ ! -s "${executable_path}" ] || [ ! -x "${executable_path}" ]; then
  echo "error: final renderer executable is missing, empty, or not executable: ${executable_path}" >&2
  exit 1
fi
if [ ! -f "${metallib_path}" ] || [ ! -s "${metallib_path}" ]; then
  echo "error: final executable-adjacent Metal library is missing or empty: ${metallib_path}" >&2
  exit 1
fi

sha256_file() {
  /usr/bin/shasum -a 256 "$1" | /usr/bin/awk '{print $1}'
}

case "${MTL_FAST_MATH:-}" in
  YES|yes|1)
    metal_setting_mode="fast-preview-non-scientific"
    ;;
  NO|no|0)
    metal_setting_mode="safe-precise"
    ;;
  *)
    echo "error: MTL_FAST_MATH must resolve to YES or NO, got: ${MTL_FAST_MATH:-<unset>}" >&2
    exit 1
    ;;
esac

case " ${SWIFT_ACTIVE_COMPILATION_CONDITIONS:-} " in
  *" PREVIEW_FAST_MATH "*)
    swift_compiled_mode="fast-preview-non-scientific"
    ;;
  *)
    swift_compiled_mode="safe-precise"
    ;;
esac

if [ "${metal_setting_mode}" != "${swift_compiled_mode}" ]; then
  echo "error: Metal math mode (${metal_setting_mode}) and compiled Swift mode (${swift_compiled_mode}) disagree" >&2
  exit 1
fi
metal_math_mode="${metal_setting_mode}"

source_selection="renderer-product-pair-xcfilelist-v1"
source_file_list="${SRCROOT}/scripts/renderer_product_pair_inputs.xcfilelist"
source_ledger="${TEMP_DIR:?TEMP_DIR is required}/renderer_product_pair_sources_v1.$$.ledger"
trap 'rm -f "${source_ledger}"' EXIT HUP INT TERM
if [ ! -f "${source_file_list}" ] || [ -L "${source_file_list}" ]; then
  echo "error: renderer product-pair xcfilelist is missing or non-regular" >&2
  exit 1
fi
canonical_root="$(/bin/realpath "${SRCROOT}")"
previous_relative_path=""
source_file_count=0
LC_ALL=C
export LC_ALL
: > "${source_ledger}"
while IFS= read -r source_entry || [ -n "${source_entry}" ]; do
  if [ -z "${source_entry}" ]; then
    echo "error: blank renderer product-pair xcfilelist entry" >&2
    exit 1
  fi
  case "${source_entry}" in
    '$(SRCROOT)/'*) relative_path="${source_entry#'$(SRCROOT)/'}" ;;
    *)
      echo "error: renderer product-pair xcfilelist entry is outside SRCROOT: ${source_entry}" >&2
      exit 1
      ;;
  esac
  case "${relative_path}" in
    ..|../*|*/../*|*/..)
      echo "error: renderer product-pair xcfilelist entry escapes SRCROOT: ${relative_path}" >&2
      exit 1
      ;;
  esac
  case "${relative_path}" in
    Blackhole.xcodeproj/project.pbxproj|scripts/renderer_product_pair_inputs.xcfilelist|scripts/write_renderer_product_pair_manifest.sh|Blackhole/*.swift|Blackhole/*.metal|Blackhole/*.metalh) ;;
    *)
      echo "error: unsupported renderer product-pair input: ${relative_path}" >&2
      exit 1
      ;;
  esac
  if [ -n "${previous_relative_path}" ] && { [ "${relative_path}" = "${previous_relative_path}" ] || [ "${relative_path}" \< "${previous_relative_path}" ]; }; then
    echo "error: renderer product-pair xcfilelist must be unique and bytewise sorted: ${relative_path}" >&2
    exit 1
  fi
  source_path="${SRCROOT}/${relative_path}"
  if [ ! -f "${source_path}" ] || [ -L "${source_path}" ]; then
    echo "error: renderer product-pair input is missing or non-regular: ${source_path}" >&2
    exit 1
  fi
  canonical_source_path="$(/bin/realpath "${source_path}")"
  case "${canonical_source_path}" in
    "${canonical_root}"/*) ;;
    *)
      echo "error: renderer product-pair input resolves outside SRCROOT: ${source_path}" >&2
      exit 1
      ;;
  esac
  source_sha256="$(sha256_file "${source_path}")"
  source_bytes="$(/usr/bin/stat -f '%z' "${source_path}")"
  printf '%s\0%s\0%s\n' "${relative_path}" "${source_sha256}" "${source_bytes}" >> "${source_ledger}"
  previous_relative_path="${relative_path}"
  source_file_count=$((source_file_count + 1))
done < "${source_file_list}"
if [ "${source_file_count}" -le 0 ]; then
  echo "error: renderer product-pair xcfilelist is empty" >&2
  exit 1
fi
source_aggregate_sha256="$(sha256_file "${source_ledger}")"

executable_sha256="$(sha256_file "${executable_path}")"
metallib_sha256="$(sha256_file "${metallib_path}")"
# Xcode user-script sandboxing only permits writes to declared outputs and the
# target temp directory.  Stage the manifest under TEMP_DIR (same volume as
# the products directory) and rename it onto the declared output path.
temporary_path="${TEMP_DIR}/.${manifest_name}.$$"
trap 'rm -f "${temporary_path}" "${source_ledger}"' EXIT HUP INT TERM

umask 022
{
  printf '{\n'
  printf '  "schema": "blackhole-renderer-product-pair-v1",\n'
  printf '  "executableFileName": "%s",\n' "${executable_name}"
  printf '  "executableSHA256": "%s",\n' "${executable_sha256}"
  printf '  "metalLibraryFileName": "%s",\n' "${metallib_name}"
  printf '  "metalLibrarySHA256": "%s",\n' "${metallib_sha256}"
  printf '  "metalLibraryLoadPolicy": "executable-adjacent-v1",\n'
  printf '  "productPairPolicy": "adjacent-sha256-manifest-v1",\n'
  printf '  "metalMathMode": "%s",\n' "${metal_math_mode}"
  printf '  "atlasStackProtocol": "schema-v3-linear-clamped-axisymmetric-local-moments-v1",\n'
  printf '  "serveTimeProtocol": "time-phase-seq-fast-v1",\n'
  printf '  "sourceSelection": "%s",\n' "${source_selection}"
  printf '  "sourceFileCount": %s,\n' "${source_file_count}"
  printf '  "sourceAggregateSHA256": "%s"\n' "${source_aggregate_sha256}"
  printf '}\n'
} > "${temporary_path}"

/bin/mv -f "${temporary_path}" "${manifest_path}"
rm -f "${source_ledger}"
trap - EXIT HUP INT TERM
