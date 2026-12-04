# CUDA geodesic probe

Experiment: how fast would the renderer's Kerr geodesic integration run on an
NVIDIA GPU, and does a port reproduce the Metal results?

The port is **not hand-written**. `extract_msl.py` preprocesses the same Metal
amalgamation Xcode builds, keeps only the top-level items reachable from
`traceKerrReferenceCorpusV2` (the opt-in per-ray Kerr reference kernel: adaptive
Dormand-Prince stepping, capture excision, thin-disk root refinement), and
applies syntactic MSL -> C++ rewrites. `msl_shim.h` supplies Metal vector types
(with Metal's buffer layout) and single-precision math, so the same code builds
as host C++ and as CUDA device code. Nothing here touches the app build.

Scope: geodesic integration and disk-hit refinement only. Emission, volume
transport, compose and the camera/interpreter stages are not ported, so the
measured speedup describes the trace kernel, not a full frame.

## Files

| file | role |
|---|---|
| `extract_msl.py` | Metal -> portable C++ extractor (generates `kerr_ref_generated.h`) |
| `msl_shim.h` | MSL compatibility layer (host + CUDA) |
| `probe.cu` | driver: CPU threads (`clang++ -x c++`) or CUDA (`nvcc`) |
| `metal_runner.swift` | Metal driver with command-buffer GPU timing |
| `gen_corpus.py` | N x N screen-grid ray corpus (a=0.9, i=60 deg, r0=1000 M) |
| `compare.py` | per-ray comparison of two output files |
| `make_bundle.sh` | Mac side: extract, dump PackedParams, run Metal + CPU, tar |
| `run_on_gpu.sh` | NVIDIA side: build, check against Metal output, time |

## Use

```bash
# Mac: Release build with the reference kernel enabled, isolated derived data
xcodebuild -project Blackhole.xcodeproj -scheme Blackhole -configuration Release \
  -derivedDataPath /private/tmp/bh_ks/dd_cuda build CODE_SIGNING_ALLOWED=NO \
  MTL_FAST_MATH=NO 'MTL_PREPROCESSOR_DEFINITIONS=$(inherited) BH_ENABLE_KERR_REFERENCE_KERNEL=1'
tools/cuda_probe/make_bundle.sh /private/tmp/bh_ks/dd_cuda /private/tmp/bh_ks/cuda_probe/bundle

# NVIDIA machine (CUDA toolkit with nvcc, python3)
tar xzf bh_cuda_probe.tar.gz && bash bh_cuda_probe/run_on_gpu.sh
```

## Acceptance

Bitwise equality is not expected (different compilers order and fuse float
operations differently). The port is accepted when, against Metal on the
512 x 512 corpus, terminal statuses agree for >= 99.9% of rays and disk-hit
event radii agree to a median relative difference near binary32 rounding.
The CPU port measured on 2026-12-04: 262140 / 262144 statuses equal (4 rays
flip between disk hit and unresolved root), event r median 4.3e-7, p99 8.4e-6.

## Results (2026-12-04)

512 x 512 corpus, kernel time only, best of 5. NVIDIA runs used the bundle
unchanged (`run_on_gpu.sh`, default `nvcc -O3 -arch=native`, FMA on).

| GPU | 512^2 rays | vs M1 Pro | 1024^2 rays | best block | rental |
|---|---|---|---|---|---|
| Apple M1 Pro 14-core (Metal) | 1109.7 ms | 1x | - | 64 | - |
| RTX 4090 (CUDA) | 36.8 ms | 30.2x | 143.0 ms | 64 | ~$0.90/h |
| H100 SXM (CUDA, MIG off) | 90.3 ms | 12.3x | 376.8 ms | 256 | ~$4.40/h |

- Metal batching is not the cause of the gap: dispatching 16384, 65536 or
  all 262144 rays per command buffer gave 1.10 s at best (re-measured during a
  video call, so the Mac numbers are noisy upward, not downward).
- H100 slower than RTX 4090 reproduced on a second run. This kernel is scalar
  FP32 with divergent per-ray step counts; it uses none of H100's tensor cores,
  FP64 or HBM advantages, while the 4090 clocks higher. Not profiled further.
- Accuracy vs Metal, identical on both NVIDIA GPUs: 262139 / 262144 terminal
  statuses equal; disk-hit event r relative difference median 8.4e-8, p99
  4.0e-6, max 7.8e-4 (none above 1e-3); accepted steps +0.002%. CUDA (FMA on)
  sits closer to Metal than the strict-FMA-off CPU build.
- Scope reminder: trace kernel only. Emission, volume transport and compose
  are not ported, so a full frame would gain less than 30x.

## Render-kernel port (production trace path)

The video scenes (`--source-model mri-eddy-volume-v1`, camera-rendered) trace
with `renderBHClassicGlobal` (CollisionInfo64 records) and convert records to
linear HDR radiance with `composeLinearRGB`. Both are extracted
(`trace_generated.h` from `integral.metal`, `compose_generated.h` from
`compose_only.metal`) and replayed by `render.cu` on the CPU or CUDA. The
interpreter/camera stages stay on the Mac: the app composes the ported HDR
with `--compose-hdr-in`.

Capture: this branch adds an opt-in, host-only hook. With
`BH_DUMP_TRACE_IO=DIR` the app writes the exact kernel inputs (full-frame
PackedParams, ComposeParams after the cloud solve, ObserverStateV1, GRMHD
units/grid, function constants) and the Metal outputs (`collisions.bin`,
`linear.bin`). With the variable unset nothing changes; with it set the
rendered PNG is byte-identical to a run without it (checked 160x90).

```bash
tools/cuda_probe/make_render_bundle.sh /private/tmp/bh_ks/dd_cuda OUT args.txt 160x90 640x360 1280x720
# NVIDIA machine
tar xzf bh_render_probe.tar.gz && bash bh_render_probe/run_render_on_gpu.sh
# Mac: compose a ported HDR into the final image
Blackhole $(cat args.txt) --width W --height H --compose-hdr-in results/WxH/linear.bin --output port.png
```

CPU port vs Metal, 160x90 volume scene (2026-12-04): terminal status equal on
14400/14400 pixels; disk-hit T relative difference median 3.4e-7; linear HDR
luminance median 3.6e-5, p99 2.8e-3; total luminance 1.6e-6. The procedural
eddy `noise` lane is the most sensitive (median 9e-4): it is a high-frequency
field of the emission point. Final PNGs composed from both HDRs on the Mac:
99.46% of pixels identical, max channel difference 2/255.
