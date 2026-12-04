#!/usr/bin/env bash
# Build the portable CUDA probe bundle on the Mac.
#   tools/cuda_probe/make_bundle.sh DERIVED_DATA OUT_DIR
# DERIVED_DATA must hold a Release build made with
#   MTL_FAST_MATH=NO 'MTL_PREPROCESSOR_DEFINITIONS=$(inherited) BH_ENABLE_KERR_REFERENCE_KERNEL=1'
# Produces OUT_DIR/bh_cuda_probe.tar.gz (sources, generated kernel, inputs,
# Metal reference outputs and timing) and validates the CPU port against Metal.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
DD="${1:?derived data path}"
OUT="${2:?output dir}"
BIN="$DD/Build/Products/Release/Blackhole"
LIB="$DD/Build/Products/Release/default.metallib"
B="$OUT/bh_cuda_probe"
rm -rf "$B"
mkdir -p "$B/gen" "$B/params" "$B/data"

cp "$HERE/probe.cu" "$HERE/msl_shim.h" "$HERE/compare.py" "$HERE/gen_corpus.py" \
   "$HERE/run_on_gpu.sh" "$B/"
python3 "$HERE/extract_msl.py" --metal-root "$ROOT/Blackhole" \
  --kernel traceKerrReferenceCorpusV2 --out "$B/gen/kerr_ref_generated.h"

# PackedParams for Kerr a=0.9 (same flags as the GEO-2 benchmark smoke).
(cd "$B/params" && "$BIN" --width 8 --height 6 --preset fast --metric kerr --spin 0.9 \
  --camX 10 --camY 0 --camZ 3 --fov 45 --roll 0 --observer-frame zamo \
  --disk-physics thin --teff-model nt --rcp 100 --kerr-escape-mult 3 \
  --presentation-mode scientific --look linear --background off --debug \
  --output image.png --dump-packed-params packed_params.bin \
  --maxSteps 3200 --h 0.02 --kerr-tol 0.0001 >/dev/null 2>&1 && rm -f image.png image.*)

python3 "$HERE/gen_corpus.py" --n 512 --out "$B/data/in512.bin"
xcrun swiftc -O -framework Metal "$HERE/metal_runner.swift" -o "$OUT/metal_runner"
"$OUT/metal_runner" "$LIB" "$B/params/packed_params.bin" "$B/data/in512.bin" \
  "$B/data/out512_metal.bin" 5 | tee "$B/data/metal_timing.txt"

clang++ -std=c++17 -O2 -ffp-contract=off -x c++ "$B/probe.cu" -I "$B" -I "$B/gen" -o "$OUT/probe_cpu"
"$OUT/probe_cpu" "$B/params/packed_params.bin" "$B/data/in512.bin" "$OUT/out512_cpu.bin" --repeat 1 | tail -1
python3 "$HERE/compare.py" "$B/data/out512_metal.bin" "$OUT/out512_cpu.bin"

tar -C "$OUT" -czf "$OUT/bh_cuda_probe.tar.gz" bh_cuda_probe
ls -la "$OUT/bh_cuda_probe.tar.gz"
