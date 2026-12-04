#!/usr/bin/env bash
# Mac side, after run_video_on_gpu.sh: compose each GPU-rendered HDR frame with
# the app's interpreter/camera stages and encode the video.
#   tools/cuda_probe/compose_video.sh BUNDLE_DIR RESULTS_DIR OUT_DIR [FPS]
# BUNDLE_DIR: the bh_video_probe directory (render_args.txt, frames.txt,
# video_size.txt).  RESULTS_DIR: the results/ directory from the GPU machine.
# BH_BIN overrides the Blackhole binary (default: /private/tmp/bh_ks/dd_cuda).
set -euo pipefail
BUNDLE="${1:?bundle dir}"; RES="${2:?results dir}"; OUT="${3:?out dir}"; FPS="${4:-12}"
BIN="${BH_BIN:-/private/tmp/bh_ks/dd_cuda/Build/Products/Release/Blackhole}"
read -r -a ARGS < "$BUNDLE/render_args.txt" || true
read -r W H < "$BUNDLE/video_size.txt" || true
mkdir -p "$OUT"
expect=$(( W * H * 16 ))
while read -r name t; do
  [[ -z "$name" ]] && continue
  hdr="$RES/frames/$name.bin"
  size=$(stat -f %z "$hdr")
  [[ "$size" == "$expect" ]] || { echo "$hdr: $size bytes, expected $expect"; exit 1; }
  [[ -f "$OUT/$name.png" ]] && continue
  "$BIN" "${ARGS[@]}" --disk-time "$t" --width "$W" --height "$H" \
    --compose-hdr-in "$hdr" --output "$OUT/$name.png" > "$OUT/$name.log" 2>&1
  echo "$name disk-time $t: $(grep -E '^compose-only exposure' "$OUT/$name.log")"
done < "$BUNDLE/frames.txt"
ffmpeg -y -loglevel error -framerate "$FPS" -i "$OUT/f%03d.png" \
  -c:v libx264 -pix_fmt yuv420p -crf 16 "$OUT/video_${W}x${H}.mp4"
ls -la "$OUT/video_${W}x${H}.mp4"
