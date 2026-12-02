#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BUILD_DIR="${BH_LAUNCHER_BUILD_DIR:-${TMPDIR:-/tmp}/gargantua-launcher}"
APP_BIN="$BUILD_DIR/GargantuaLauncher"
COMPILE_ONLY=0
SWIFTC="${BH_SWIFTC:-$(xcrun --find swiftc)}"
MACOS_SDK="${BH_MACOS_SDK:-$(xcrun --sdk macosx --show-sdk-path)}"

case "${1:-}" in
  "") ;;
  --compile-only) COMPILE_ONLY=1 ;;
  -h|--help)
    echo "Usage: $(basename "$0") [--compile-only]"
    exit 0
    ;;
  *)
    echo "Unknown argument: $1" >&2
    echo "Usage: $(basename "$0") [--compile-only]" >&2
    exit 64
    ;;
esac

# Keep this list explicit and deterministic. These are the same nine Swift
# sources in the GargantuaLauncher Xcode target; omitting any Preview source or
# ProcessLogCapture makes direct swiftc builds fail with missing-type errors.
SOURCES=(
  "$ROOT/tools/GargantuaLauncher/LauncherModels.swift"
  "$ROOT/tools/GargantuaLauncher/Preview/PreviewCameraState.swift"
  "$ROOT/tools/GargantuaLauncher/Preview/PreviewRenderSettings.swift"
  "$ROOT/tools/GargantuaLauncher/Preview/PreviewServer.swift"
  "$ROOT/tools/GargantuaLauncher/Preview/InteractivePreviewViewport.swift"
  "$ROOT/tools/GargantuaLauncher/ProcessLogCapture.swift"
  "$ROOT/tools/GargantuaLauncher/RenderCommandPlanner.swift"
  "$ROOT/tools/GargantuaLauncher/LauncherExecution.swift"
  "$ROOT/tools/GargantuaLauncher/GargantuaLauncher.swift"
)

for source in "${SOURCES[@]}"; do
  if [[ ! -f "$source" ]]; then
    echo "Missing GargantuaLauncher source: $source" >&2
    exit 66
  fi
done

mkdir -p "$BUILD_DIR"
APP_TMP="$BUILD_DIR/.GargantuaLauncher.$$"
trap 'rm -f "$APP_TMP"' EXIT
"$SWIFTC" -sdk "$MACOS_SDK" -parse-as-library \
  "${SOURCES[@]}" \
  -framework SwiftUI \
  -framework AppKit \
  -o "$APP_TMP"
mv -f "$APP_TMP" "$APP_BIN"

if [[ "$COMPILE_ONLY" == "1" ]]; then
  echo "GargantuaLauncher compile-only smoke passed: $APP_BIN"
  exit 0
fi

cd "$ROOT"
exec "$APP_BIN"
