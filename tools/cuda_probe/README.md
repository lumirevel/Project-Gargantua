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
