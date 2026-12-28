#!/usr/bin/env bash
# Scene-file render for the launcher (Scene panel).
#
# usage: run_scene.sh [--build] [--mri-library PATH] -- RENDERER_ARGS...
#
# Builds the Release renderer into the derived-data path run_pipeline.sh uses
# (when --build is given), then runs the renderer itself with the arguments
# after "--". The scene file carries every route flag, so no pipeline route
# defaults are added: the launcher renders exactly what the scene says.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

# Shows this render in the render monitor when that is running (BH_RENDER_MONITOR=0: never, =timing: without progress).
if [[ -r "$ROOT/tools/render-monitor/attach.sh" ]]; then
  source "$ROOT/tools/render-monitor/attach.sh"
  render_monitor_attach "${BASH_SOURCE[0]}" "$@"
fi

DD="${BH_DERIVED_DATA_PATH:-/tmp/BlackholeDD_rebuild}"
CONF=Release
BUILD=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --build) BUILD=1; shift ;;
    --mri-library) export BH_MRI_V2_LIBRARY="$2"; shift 2 ;;
    --) shift; break ;;
    *) echo "run_scene.sh: unknown option $1" >&2; exit 64 ;;
  esac
done

if [[ "$BUILD" -eq 1 ]]; then
  echo "== Build (Release, $DD)"
  xcodebuild -project "$ROOT/Blackhole.xcodeproj" -scheme Blackhole -configuration "$CONF" \
    -derivedDataPath "$DD" build >/dev/null
  echo "build completed"
fi

BIN="$DD/Build/Products/$CONF/Blackhole"
if [[ ! -x "$BIN" ]]; then
  echo "error: no renderer at $BIN; turn off Skip build" >&2
  exit 1
fi
cd "$ROOT"
export BH_PROJECT_ROOT="$ROOT"
exec "$BIN" "$@"
