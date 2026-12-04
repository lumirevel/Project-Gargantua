#!/usr/bin/env bash
# Mac side of the render-kernel port.
#   tools/cuda_probe/make_render_bundle.sh DERIVED_DATA OUT_DIR ARGS_FILE WxH [WxH ...]
# DERIVED_DATA: Release build of this branch (it contains the opt-in
#   BH_DUMP_TRACE_IO capture hook).  ARGS_FILE: render arguments without
#   --width/--height/--output.  For each size the scene is rendered on Metal
#   with the capture hook on; the capture (kernel inputs + Metal collisions and
#   linear HDR) goes into the bundle.  The smallest capture is also replayed on
#   the CPU port and compared, as a gate before anything is shipped.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
DD="${1:?derived data}"; OUT="${2:?out dir}"; ARGS_FILE="${3:?args file}"; shift 3
BIN="$DD/Build/Products/Release/Blackhole"
B="$OUT/bh_render_probe"
rm -rf "$B"
mkdir -p "$B/gen" "$B/captures"
read -r -a ARGS < "$ARGS_FILE"
cp "$ARGS_FILE" "$B/render_args.txt"

cp "$HERE/render.cu" "$HERE/msl_shim.h" "$HERE/compare_frame.py" "$HERE/run_render_on_gpu.sh" "$B/"
python3 "$HERE/extract_msl.py" --metal-root "$ROOT/Blackhole" \
  --kernel renderBHClassicGlobal --out "$B/gen/trace_generated.h"
python3 "$HERE/extract_msl.py" --metal-root "$ROOT/Blackhole" --unit compose_only.metal \
  --kernel composeLinearRGB --kernel composeCloudHist --kernel composeSolveCloudStats \
  --out "$B/gen/compose_generated.h"

first=""
for size in "$@"; do
  w=${size%x*}; h=${size#*x}
  cap="$B/captures/${w}x${h}"
  start=$(date +%s)
  BH_DUMP_TRACE_IO="$cap" "$BIN" "${ARGS[@]}" --width "$w" --height "$h" \
    --output "$OUT/metal_${w}x${h}.png" > "$OUT/metal_${w}x${h}.log" 2>&1
  echo "Metal ${w}x${h}: $(( $(date +%s) - start )) s wall" | tee "$cap/metal_timing.txt"
  python3 - "$cap" <<'PY'
import glob, sys
cap = sys.argv[1]
base = open(f"{cap}/compose_base_params.bin", "rb").read()
for path in glob.glob(f"{cap}/trace_params_*.bin"):
    tile = open(path, "rb").read()
    diff = [i for i in range(0, 768, 4) if tile[i:i + 4] != base[i:i + 4]]
    if any(i > 20 for i in diff):
        sys.exit(f"{path}: tile PackedParams differ beyond width/height/offset: {diff}")
PY
  rm -f "$cap"/trace_params_*.bin
  [[ -z "$first" ]] && first="$cap"
done

# Gate: CPU port vs Metal on the smallest capture.
fc=$(python3 -c "import json,sys; fc=json.load(open(sys.argv[1]))['fc']; print(' '.join([f'-DBH_FC_0={fc[0]}']+[f'-DBH_FC_{i}={v}u' for i,v in enumerate(fc) if i]))" "$first/function_constants.json")
clang++ -std=c++17 -O2 -ffp-contract=off $fc -x c++ "$B/render.cu" -I "$B" -I "$B/gen" -o "$OUT/render_cpu"
mkdir -p "$OUT/cpu_gate"
"$OUT/render_cpu" "$first" "$OUT/cpu_gate" --repeat 1 | tail -2
python3 "$HERE/compare_frame.py" "$first" "$OUT/cpu_gate"

tar -C "$OUT" -czf "$OUT/bh_render_probe.tar.gz" bh_render_probe
ls -la "$OUT/bh_render_probe.tar.gz"
