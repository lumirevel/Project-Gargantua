#!/usr/bin/env bash
# Run on the rented NVIDIA machine, inside the unpacked bundle directory:
#   bash run_on_gpu.sh
# Needs: nvidia driver, CUDA toolkit (nvcc), python3.  Writes results/ and
# prints a summary; copy results/summary.txt back.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p results
exec > >(tee results/summary.txt) 2>&1

echo "== machine"
nvidia-smi --query-gpu=name,driver_version,memory.total,clocks.max.sm --format=csv
nvcc --version | tail -2

echo "== build"
# default: FMA contraction on (what a production CUDA port would ship)
nvcc -std=c++17 -O3 -arch=native -I . -I gen probe.cu -o probe_cuda
# strict: no FMA contraction, closest to the CPU reference build
nvcc -std=c++17 -O3 -arch=native -fmad=false -I . -I gen probe.cu -o probe_cuda_nofma
nvcc -std=c++17 -O3 -arch=native -I . -I gen probe.cu --resource-usage -c -o /dev/null 2>&1 \
  | grep -E "trace_kernel|registers" | head -4 || true

echo "== correctness vs Metal (512x512 rays)"
./probe_cuda params/packed_params.bin data/in512.bin results/out512_cuda.bin --repeat 1 --block 64 >/dev/null
python3 compare.py data/out512_metal.bin results/out512_cuda.bin
./probe_cuda_nofma params/packed_params.bin data/in512.bin results/out512_cuda_nofma.bin --repeat 1 --block 64 >/dev/null
echo "-- no-FMA build:"
python3 compare.py data/out512_metal.bin results/out512_cuda_nofma.bin | sed -n 2,4p

echo "== timing (best of 5; kernel time only)"
for block in 32 64 128 256; do
  echo "-- block $block"
  ./probe_cuda params/packed_params.bin data/in512.bin results/tmp.bin --repeat 5 --block "$block" | tail -1
done
echo "-- 1024x1024 rays, block 64"
python3 gen_corpus.py --n 1024 --out data/in1024.bin >/dev/null
./probe_cuda params/packed_params.bin data/in1024.bin results/tmp.bin --repeat 5 --block 64 | tail -1
rm -f results/tmp.bin

echo "== Metal reference on the Mac (from the bundle)"
cat data/metal_timing.txt
