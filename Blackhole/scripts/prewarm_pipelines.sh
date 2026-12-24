#!/usr/bin/env bash
# Compile the Metal pipelines of the common render variants ahead of use.
#
# Renders each variant of prewarm_variants.txt once at 160x90 with the
# current build (BH_DERIVED_DATA_PATH, as run_pipeline.sh). The compiled
# pipelines land in the persistent pipeline archive
# (Sources/Render/Core/PipelineArchiveCache.swift) and the OS Metal cache, so
# the first real render of each variant skips the 30-60 s backend compile.
# Output images are throwaway; nothing in the repository is written.
#
# Runs once per metallib: a stamp named by the metallib sha256 skips repeat
# runs (Swift-only rebuilds keep the same metallib). run_pipeline.sh starts
# it with --background after each build unless BH_PREWARM=0.
#
# usage: prewarm_pipelines.sh [--background] [--force] [--variants FILE]
set -uo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SCRIPT_DIR="$ROOT_DIR/Blackhole/scripts"
DERIVED_DATA_PATH="${BH_DERIVED_DATA_PATH:-/tmp/BlackholeDD_rebuild}"
PRODUCTS="$DERIVED_DATA_PATH/Build/Products/Release"
VARIANTS="$SCRIPT_DIR/prewarm_variants.txt"
BACKGROUND=0
FORCE=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --background) BACKGROUND=1 ;;
    --force) FORCE=1 ;;
    --variants) VARIANTS="$2"; shift ;;
    -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
    *) echo "prewarm: unknown argument $1" >&2; exit 2 ;;
  esac
  shift
done

if [[ "${BH_PREWARM:-1}" == "0" ]]; then exit 0; fi
if [[ ! -f "$PRODUCTS/default.metallib" || ! -x "$PRODUCTS/Blackhole" ]]; then
  echo "prewarm: no built renderer at $PRODUCTS" >&2
  exit 1
fi

STATE="$DERIVED_DATA_PATH/bh_prewarm"
mkdir -p "$STATE"
SHA="$(/usr/bin/shasum -a 256 "$PRODUCTS/default.metallib" | awk '{print $1}')"
STAMP="$STATE/$SHA.done"
LOG="$STATE/$SHA.log"
if [[ "$FORCE" -eq 0 && -f "$STAMP" ]]; then exit 0; fi

if [[ "$BACKGROUND" -eq 1 ]]; then
  # Detach at background QoS so the render that follows the build keeps
  # priority; the caller returns at once.
  args=()
  [[ "$FORCE" -eq 1 ]] && args+=(--force)
  nohup /usr/sbin/taskpolicy -b "$0" ${args[@]+"${args[@]}"} --variants "$VARIANTS" \
    >>"$LOG" 2>&1 </dev/null &
  echo "$LOG"
  exit 0
fi

# One prewarm per DerivedData at a time; a lock left by a dead run is stale.
LOCK="$STATE/lock"
if ! mkdir "$LOCK" 2>/dev/null; then
  if kill -0 "$(cat "$LOCK/pid" 2>/dev/null)" 2>/dev/null; then
    echo "prewarm: already running (pid $(cat "$LOCK/pid"))"
    exit 0
  fi
  rm -rf "$LOCK"; mkdir "$LOCK" || exit 1
fi
echo $$ > "$LOCK/pid"
trap 'rm -rf "$LOCK"' EXIT

OUT="$STATE/out"
mkdir -p "$OUT"
cd "$ROOT_DIR" || exit 1
echo "prewarm start $(date '+%F %T') metallib=$SHA variants=$VARIANTS"
total_start=$(date +%s)
failed=0
while IFS= read -r line; do
  line="${line%%#*}"
  read -r name rest <<<"$line"
  [[ -z "${name:-}" ]] && continue
  # shellcheck disable=SC2206
  args=($rest)
  start=$(date +%s)
  BH_RENDER_MONITOR=0 BH_PREWARM=0 BH_DERIVED_DATA_PATH="$DERIVED_DATA_PATH" "$ROOT_DIR/run_pipeline.sh" \
    --no-build "${args[@]}" --width 160 --height 90 --output "$OUT/$name.png" \
    >"$OUT/$name.log" 2>&1
  rc=$?
  [[ $rc -ne 0 ]] && failed=$((failed + 1))
  echo "prewarm $name rc=$rc wall=$(( $(date +%s) - start ))s"
done <"$VARIANTS"
echo "prewarm done $(date '+%F %T') wall=$(( $(date +%s) - total_start ))s failed=$failed"
# Stamp even with failures (logged above) so a broken variant does not make
# every build retry the whole list.
touch "$STAMP"
