#!/usr/bin/env bash
# Mac side of a video rendered with the ported trace on an NVIDIA GPU.
#   tools/cuda_probe/make_video_bundle.sh DERIVED_DATA OUT_DIR ARGS_FILE WxH FRAMES [STEP] [START]
# Frame i uses --disk-time START + i*STEP (defaults 0 and 1, the
# mri_eddy_volume_v1 video).  ARGS_FILE holds the scene arguments; any
# --disk-time/--width/--height/--output in it are dropped.
#
# Per frame the app runs in capture-only mode (BH_DUMP_TRACE_IO_ONLY=1): it
# writes the exact kernel inputs for WxH and exits without tracing, about one
# second per frame.  --trace-hdr-direct off keeps the collision64 path the port
# replays (large frames otherwise select the fused hdr32-direct trace).  The
# cloud statistics pass runs on the GPU from compose_params_presolve.bin.
#
# SSAA=N (env, default 1) traces at (W*N)x(H*N) and lets the Mac compose
# downsample by N (--downsample N), as run_pipeline.sh --ssaa N does.
#
# A gate capture (full Metal render at 640x360 of the first frame, with its
# collisions and linear HDR) goes into the bundle so the GPU run can check
# itself against Metal before rendering the frames.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
DD="${1:?derived data}"; OUT="${2:?out dir}"; ARGS_FILE="${3:?args file}"
SIZE="${4:?WxH}"; FRAMES="${5:?frame count}"; STEP="${6:-1}"; START="${7:-0}"
BIN="$DD/Build/Products/Release/Blackhole"
SSAA="${SSAA:-1}"
OW=${SIZE%x*}; OH=${SIZE#*x}
W=$((OW * SSAA)); H=$((OH * SSAA))
B="$OUT/bh_video_probe"
rm -rf "$B"
mkdir -p "$B/gen" "$B/captures"

read -r -a RAW < "$ARGS_FILE"
ARGS=()
for ((i = 0; i < ${#RAW[@]}; i++)); do
  case "${RAW[$i]}" in
    --disk-time|--width|--height|--output|--downsample) i=$((i + 1)) ;;
    *) ARGS+=("${RAW[$i]}") ;;
  esac
done
printf '%s ' "${ARGS[@]}" > "$B/render_args.txt"
echo >> "$B/render_args.txt"
echo "$W $H $SSAA" > "$B/video_size.txt"

cp "$HERE/render.cu" "$HERE/msl_shim.h" "$HERE/compare_frame.py" "$HERE/run_video_on_gpu.sh" "$B/"
python3 "$HERE/extract_msl.py" --metal-root "$ROOT/Blackhole" \
  --kernel renderBHClassicGlobal --out "$B/gen/trace_generated.h"
python3 "$HERE/extract_msl.py" --metal-root "$ROOT/Blackhole" --unit compose_only.metal \
  --kernel composeLinearRGB --kernel composeCloudHist --kernel composeSolveCloudStats \
  --out "$B/gen/compose_generated.h"

t0=$(awk -v s="$START" 'BEGIN { printf "%g", s }')
gate="$B/captures/gate"
start=$(date +%s)
BH_DUMP_TRACE_IO="$gate" "$BIN" "${ARGS[@]}" --disk-time "$t0" --width 640 --height 360 \
  --trace-hdr-direct off --output "$OUT/gate_640x360.png" > "$OUT/gate.log" 2>&1
find "$gate" -name "trace_params_*.bin" -delete
echo "gate: Metal 640x360 disk-time $t0, $(( $(date +%s) - start )) s"

: > "$B/frames.txt"
for ((i = 0; i < FRAMES; i++)); do
  name=$(printf "f%03d" "$i")
  t=$(awk -v s="$START" -v d="$STEP" -v i="$i" 'BEGIN { printf "%g", s + i * d }')
  cap="$B/captures/$name"
  BH_DUMP_TRACE_IO="$cap" BH_DUMP_TRACE_IO_ONLY=1 "$BIN" "${ARGS[@]}" --disk-time "$t" \
    --width "$W" --height "$H" --downsample "$SSAA" --trace-hdr-direct off --output "$OUT/capture_$name.png" \
    > "$OUT/capture_$name.log" 2>&1
  [[ -f "$cap/capture_complete.txt" && -f "$cap/compose_params_presolve.bin" ]] || {
    echo "capture $name failed, see $OUT/capture_$name.log"; exit 1; }
  find "$cap" -name "trace_params_*.bin" -delete
  echo "$name $t" >> "$B/frames.txt"
done
echo "captured $FRAMES frames: trace ${W}x${H}, output ${OW}x${OH} (ssaa $SSAA)"

# Every frame must replay the same kernel variant at the requested size.
python3 - "$B" "$W" "$H" <<'PY'
import json, struct, sys
from pathlib import Path
b, w, h = Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
ref = json.loads((b / "captures/gate/function_constants.json").read_text())
for line in (b / "frames.txt").read_text().split("\n"):
    if not line:
        continue
    cap = b / "captures" / line.split()[0]
    fc = json.loads((cap / "function_constants.json").read_text())
    if fc["fc"] != ref["fc"] or fc["traceKernel"] != ref["traceKernel"]:
        sys.exit(f"{cap.name}: kernel variant differs from the gate: {fc}")
    pw, ph, fw, fh = struct.unpack_from("<4I", (cap / "compose_base_params.bin").read_bytes())
    if (pw, ph, fw, fh) != (w, h, w, h):
        sys.exit(f"{cap.name}: params are {pw}x{ph}/{fw}x{fh}, expected {w}x{h}")
print("frame captures consistent")
PY

tar -C "$OUT" -czf "$OUT/bh_video_probe.tar.gz" bh_video_probe
ls -la "$OUT/bh_video_probe.tar.gz"
