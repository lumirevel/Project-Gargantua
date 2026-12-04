#!/usr/bin/env bash
# Run on the rented NVIDIA machine inside the unpacked video bundle:
#   bash run_video_on_gpu.sh
# Builds the ported trace + cloud statistics + collision->linear stages,
# checks the build against the Metal gate capture, then renders every frame in
# frames.txt to results/frames/<name>.bin (linear float4 HDR, W*H*16 bytes at
# the trace size), compressed losslessly with zstd -1 when available (about
# 56% of the size; install with apt-get install -y zstd), else gzip -1.
# COMPRESS=0 keeps raw files.  Re-running skips frames that are already done.
# Bring back results/ (summary.txt + frames/):
#   tar cf results.tar results
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p results/frames results/gate tmp_frame
exec > >(tee -a results/summary.txt) 2>&1

echo "== machine"
nvidia-smi --query-gpu=name,driver_version,memory.total,clocks.max.sm --format=csv
nvcc --version | tail -2
df -h . | tail -1

flags=$(python3 - captures/gate/function_constants.json <<'PY'
import json, sys
fc = json.load(open(sys.argv[1]))["fc"]
print(" ".join([f"-DBH_FC_0={fc[0]}"] + [f"-DBH_FC_{i}={v}u" for i, v in enumerate(fc) if i]))
PY
)
if [[ ! -x render_cuda ]]; then
  echo "== build ($flags)"
  start=$(date +%s)
  nvcc -std=c++17 -O3 -arch=native --expt-relaxed-constexpr -w $flags \
    -I . -I gen render.cu -o render_cuda
  echo "build took $(( $(date +%s) - start )) s"
fi

echo "== gate: replay the Metal 640x360 capture"
./render_cuda captures/gate results/gate --repeat 1 --block 16x16 | grep -E "^(device|best|cloud|frame)"
python3 compare_frame.py captures/gate results/gate
rm -f results/gate/collisions.bin

read -r W H S < video_size.txt || true
echo "== frames (trace ${W}x${H}, ssaa ${S:-1})"
# Finished frames appear in results/frames only complete (written in
# tmp_frame, then moved), so a resumed run never skips a partial file.
store() {
  local name="$1" raw=tmp_frame/linear.bin
  if [[ "${COMPRESS:-1}" == 0 ]]; then
    mv "$raw" "results/frames/$name.bin"
  elif command -v zstd > /dev/null; then
    zstd -q -1 -T0 -f "$raw" -o "tmp_frame/$name.bin.zst"
    mv "tmp_frame/$name.bin.zst" results/frames/
  else
    gzip -1 -c "$raw" > "tmp_frame/$name.bin.gz"
    mv "tmp_frame/$name.bin.gz" results/frames/
  fi
  rm -f "$raw"
}
total_start=$(date +%s)
while read -r name t; do
  [[ -z "$name" ]] && continue
  if compgen -G "results/frames/$name.bin*" > /dev/null; then
    echo "$name done earlier"
    continue
  fi
  ./render_cuda "captures/$name" tmp_frame --video 1 --block 16x16 > tmp_frame/log.txt
  store "$name"
  echo "$name disk-time $t: $(grep -E '^best' tmp_frame/log.txt | sed 's/^best: //'); $(grep -E '^cloud solve' tmp_frame/log.txt)"
done < frames.txt
echo "frames took $(( $(date +%s) - total_start )) s in total"
du -sh results/frames
