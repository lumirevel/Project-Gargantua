#!/usr/bin/env bash
# Run on the rented NVIDIA machine inside the unpacked render bundle:
#   bash run_render_on_gpu.sh
# Builds the ported trace + collision->linear stages, replays every capture in
# captures/, compares with the Metal output stored next to it, and writes
# results/<capture>/linear.bin for the Mac to compose into a PNG.
# Bring back: results/summary.txt and results/*/linear.bin (or the whole
# results/ directory as a tarball: tar czf results.tgz results).
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p results
exec > >(tee results/summary.txt) 2>&1

echo "== machine"
nvidia-smi --query-gpu=name,driver_version,memory.total,clocks.max.sm --format=csv
nvcc --version | tail -2

fc_flags() {  # function constants of a capture -> -DBH_FC_n=...
  python3 - "$1/function_constants.json" <<'PY'
import json, sys
fc = json.load(open(sys.argv[1]))["fc"]
print(" ".join([f"-DBH_FC_0={fc[0]}"] + [f"-DBH_FC_{i}={v}u" for i, v in enumerate(fc) if i]))
PY
}

for cap in captures/*/; do
  name=$(basename "$cap")
  flags=$(fc_flags "$cap")
  bin="render_cuda_$(echo "$flags" | tr -cd '0-9')"
  if [[ ! -x "$bin" ]]; then
    echo "== build ($flags)"
    start=$(date +%s)
    nvcc -std=c++17 -O3 -arch=native --expt-relaxed-constexpr -w $flags \
      -I . -I gen render.cu -o "$bin"
    echo "build took $(( $(date +%s) - start )) s"
  fi
  echo "== capture $name"
  mkdir -p "results/$name"
  for block in 8x8 16x8 16x16; do
    echo "-- block $block"
    ./"$bin" "$cap" "results/$name" --repeat 3 --block "$block" | grep -E "^(device|best|frame)"
  done
  echo "-- correctness vs Metal (last run above)"
  python3 compare_frame.py "$cap" "results/$name"
  echo "-- Metal on the Mac (process wall time incl. setup and compose):"
  cat "$cap/metal_timing.txt"
done
