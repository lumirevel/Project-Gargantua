#!/usr/bin/env bash
# Mac side, after run_video_on_gpu.sh: compose each GPU-rendered HDR frame with
# the app's interpreter/camera stages and encode the video.
#   tools/cuda_probe/compose_video.sh BUNDLE_DIR RESULTS_DIR OUT_DIR [FPS]
# BUNDLE_DIR: the bh_video_probe directory (render_args.txt, frames.txt,
# video_size.txt).  RESULTS_DIR: the results/ directory from the GPU machine.
# Frames may be raw (.bin) or compressed (.bin.zst / .bin.gz).  With ssaa N
# the HDR is at the trace size and compose downsamples it (--downsample N).
# BH_BIN overrides the Blackhole binary (default: /private/tmp/bh_ks/dd_cuda).
set -euo pipefail
BUNDLE="${1:?bundle dir}"; RES="${2:?results dir}"; OUT="${3:?out dir}"; FPS="${4:-12}"
BIN="${BH_BIN:-/private/tmp/bh_ks/dd_cuda/Build/Products/Release/Blackhole}"
read -r -a ARGS < "$BUNDLE/render_args.txt" || true
read -r W H S < "$BUNDLE/video_size.txt" || true
S=${S:-1}
mkdir -p "$OUT"
expect=$(( W * H * 16 ))
tmp="$OUT/.frame.bin"
trap 'rm -f "$tmp"' EXIT
while read -r name t; do
  [[ -z "$name" ]] && continue
  [[ -f "$OUT/$name.png" ]] && continue
  src="$RES/frames/$name.bin"
  if [[ -f "$src" ]]; then hdr="$src"
  elif [[ -f "$src.zst" ]]; then zstd -q -d -f "$src.zst" -o "$tmp"; hdr="$tmp"
  elif [[ -f "$src.gz" ]]; then gzip -dc "$src.gz" > "$tmp"; hdr="$tmp"
  else echo "missing $src"; exit 1; fi
  size=$(stat -f %z "$hdr")
  [[ "$size" == "$expect" ]] || { echo "$hdr: $size bytes, expected $expect"; exit 1; }
  # --chunk W*H: compose the frame as one band.  With the default chunk
  # (160000 px) the hdr32-file compose leaves every band after the first black.
  "$BIN" "${ARGS[@]}" --disk-time "$t" --width "$W" --height "$H" --downsample "$S" --chunk $(( W * H )) \
    --compose-hdr-in "$hdr" --output "$OUT/$name.png" > "$OUT/$name.log" 2>&1
  echo "$name disk-time $t: $(grep -E '^compose-only exposure' "$OUT/$name.log")"
done < "$BUNDLE/frames.txt"
ffmpeg -y -loglevel error -framerate "$FPS" -i "$OUT/f%03d.png" \
  -c:v libx264 -pix_fmt yuv420p -crf 16 "$OUT/video_$((W / S))x$((H / S)).mp4"
ls -la "$OUT/video_$((W / S))x$((H / S)).mp4"
