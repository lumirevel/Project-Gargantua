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

### RTX 4090 results (2026-12-04)

RTX 4090 (CUDA 12.8, driver 595.112), `-O3 -arch=native`, default FMA
contraction. Build of the extracted trace header: 210 s. CUDA time is the best
of three runs of trace plus collision->linear. Metal time is the sum of the
per-tile trace command-buffer GPU times on an M1 Pro (`BH_GPU_TIMING=1`, 50 px
tiles, as the app renders).

| size | Metal trace GPU | CUDA trace + linear | ratio | Metal process wall |
| --- | --- | --- | --- | --- |
| 160x90 | - | 110 ms (8x8) | - | 3 s |
| 640x360 | 17.7 s | 314 ms (16x16) | 56x | 18-28 s |
| 1280x720 | 67.5 s | 1.044 s (16x16) | 65x | 69-94 s |

Correctness vs the Metal capture, all three sizes:
- Terminal status is equal on 100% of the 1,166,400 pixels; w-lane class
  mismatches 0; non-finite pixels 0.
- Sky escape direction max abs difference is 1.2e-7.
- Disk-hit T relative difference: median 2.2e-7, p99 4.3e-6.
- Linear luminance relative difference: median 2.5e-5, p99 2.0e-3. Total
  luminance: 2.1e-5 (1280x720) and 1.8e-6 (640x360).

The worst pixel at 1280x720 differs by 52% in luminance. Pixels above 2%
number 779 (0.09% of source pixels). They are spread evenly over the frame and
are not a structure. The CPU port without FMA shows the same class of pixels
(160x90 max 38%), so the cause is float-order sensitivity of the volume path,
not CUDA.

PNG check: compose with `--compose-hdr-in` is not deterministic on the Mac.
The same Metal HDR composed twice gives 98.97% identical pixels, with 23
pixels flipping between black and a single saturated channel (255).
Metal-vs-CUDA HDR gives 98.63% identical pixels with 29 such flips. The PNG
difference is therefore mostly interpreter-stage noise, and the HDR statistics
above are the physics comparison.

### Correction: the video scene runs the KS volume route (2026-12-04)

The RTX 4090 render-port results above were measured on the **thin-surface
route**, not on the route of the `mri_eddy_volume_v1` video. `args.txt` was
built from the video script's binary-level flags. But `run_pipeline.sh`
appends the `mri-eddy-volume-v1` science-regime defaults:
`--disk-volume-ks-v1 1 --kerr-chart ks --realism-profile mri-eddy-thin-disk-v1 --thin-limb-law grey-eddington-mono-v1 --look linear --background off`
plus disk settings. Without them the binary renders the thin surface. On the
thin surface `--disk-time` changes only the procedural `noise` lane, and
compose applies that lane as a cloud texture. The full flag set is in
`video_args_mri_eddy_volume_v1.txt`. A capture made with these flags is
byte-identical (params and Metal linear HDR) to one made through
`run_pipeline.sh` (160x90).

On the volume route the trace record carries the final radiance (w = 2), and
radiance is time-dependent: disk time 0 vs 2 changes luminance by a median of
27% per pixel. The kernel and function constants are the same
(`renderBHClassicGlobal`, fc 1,0,0,1,0,0,0); PackedParams select the route.

CPU port vs Metal on the volume route, 160x90 (`-ffp-contract=off`):
- Terminal status is equal on 14400/14400 pixels.
- Linear luminance relative difference: median 7.3e-4, p99 4.2e-2, max 0.47.
  Total luminance: 1.1e-4.
- Final PNGs composed from both HDRs: 93.76% identical, max channel difference
  4/255, mean 0.033. Auto exposure from the two HDRs differs by 0.9%.
- Composing the same HDR twice is byte-identical on this route.
- The volume march amplifies float differences more than the thin surface
  does (adaptive sub-steps, exp/pow implementations).

Metal on the volume route: 160x90 in 7-8 s (thin: 3 s). The original video
took 158 s per 1280x720 frame.

### SSAA for the video pipeline

`SSAA=2 make_video_bundle.sh ... 3840x2160 48` traces at 7680x4320 and records
`7680 4320 2` in `video_size.txt`. `compose_video.sh` then composes with
`--downsample 2`, as `run_pipeline.sh --ssaa 2` does (`--width 2W --height 2H --downsample 2`).
The downsample happens in the interpreter compose, so the GPU returns
full-trace-size HDR. One frame is 530 MB raw; `run_video_on_gpu.sh` stores
frames with `zstd -1` (lossless, about 56% on a volume-route frame) or
`gzip -1`.

Check at 320x180 ssaa 2 (trace 640x360, disk time 0):
- A capture-only frame is byte-identical to a full Metal capture (all params).
- The CPU-port HDR and the Metal HDR, both composed with downsample 2:
  94.85% of pixels identical, max channel difference 5/255.
- The app's direct render and the compose of its own HDR differ (mean
  2.0/255). Auto exposure differs by 0.34% between the gpu-full-compose and
  hdr32-file compose paths. This is an interpreter-path difference, the same
  for every frame of a composed video.

Mac compose of a 7680x4320 HDR to 3840x2160: 10 s.

### 4K ssaa 2 video on the RTX 4090 (2026-12-04)

`mri_eddy_volume_v1`: 48 frames at disk time 0-47, traced at 7680x4320 and
composed to 3840x2160 (ssaa 2) at 12 fps.
- GPU: 63.0-64.3 s per frame trace; 51 min 38 s for all frames; about $0.87
  for the whole session. Stored as zstd: 13 GiB.
- Gate (Metal 640x360, volume route):
  - Terminal status is equal on 100% of pixels.
  - Luminance relative difference: median 2.2e-4, p99 3.5e-2. Total luminance:
    2.8e-6.
  - No non-finite pixels.
- Mac compose: about 11 s per frame.

Compose bug found on the way: `--compose-hdr-in` (hdr32-file compose)
composes only the first `--chunk` band (default 160000 px); every later band
comes out black. This was seen at 640x360 with or without downsample.
`compose_video.sh` passes `--chunk W*H`. The root cause is not yet found.
PNG comparisons made earlier through this path at sizes above one chunk
compared mostly-black images; the HDR-level statistics are unaffected.
