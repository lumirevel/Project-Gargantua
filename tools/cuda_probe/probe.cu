// Runs the extracted traceKerrReferenceCorpusV2 kernel on the CPU or on an
// NVIDIA GPU with the same packed inputs the Metal runner uses, and writes the
// same 176-byte output records.
//
// CPU:  clang++ -std=c++17 -O2 -ffp-contract=off -x c++ probe.cu -I gen -o probe_cpu
// CUDA: nvcc -std=c++17 -O3 -arch=native -fmad=false probe.cu -I gen -o probe_cuda
//
// usage: probe PARAMS(768 B) INPUTS(96 B/ray) OUTPUTS [--repeat N] [--threads N]
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <thread>
#include <vector>

#include "msl_shim.h"

namespace bhm {
#include "kerr_ref_generated.h"
}  // namespace bhm

using bhm::KerrReferenceRayInputV2;
using bhm::KerrReferenceRayOutputV2;
using bhm::Params;

static_assert(sizeof(Params) == 768, "PackedParams must stay 768 bytes");
static_assert(sizeof(KerrReferenceRayInputV2) == 96, "input record ABI");
static_assert(sizeof(KerrReferenceRayOutputV2) == 176, "output record ABI");

static std::vector<unsigned char> read_file(const char* path) {
    FILE* f = std::fopen(path, "rb");
    if (!f) { std::fprintf(stderr, "cannot open %s\n", path); std::exit(2); }
    std::fseek(f, 0, SEEK_END);
    long size = std::ftell(f);
    std::fseek(f, 0, SEEK_SET);
    std::vector<unsigned char> data(size_t(size > 0 ? size : 0));
    if (size > 0 && std::fread(data.data(), 1, data.size(), f) != data.size()) {
        std::fprintf(stderr, "short read %s\n", path); std::exit(2);
    }
    std::fclose(f);
    return data;
}

static double now_s() {
    using clock = std::chrono::steady_clock;
    return std::chrono::duration<double>(clock::now().time_since_epoch()).count();
}

#if defined(__CUDACC__)
#include <cuda_runtime.h>

#define CK(x) do { cudaError_t e_ = (x); if (e_ != cudaSuccess) { \
    std::fprintf(stderr, "CUDA %s: %s\n", #x, cudaGetErrorString(e_)); std::exit(3); } } while (0)

__constant__ Params gParams;

__global__ void trace_kernel(const KerrReferenceRayInputV2* in,
                             KerrReferenceRayOutputV2* out, unsigned n) {
    unsigned gid = blockIdx.x * blockDim.x + threadIdx.x;
    if (gid < n) bhm::traceKerrReferenceCorpusV2(gParams, in, out, gid);
}

static double run(const Params& params, const std::vector<KerrReferenceRayInputV2>& in,
                  std::vector<KerrReferenceRayOutputV2>& out, int repeat, int block) {
    unsigned n = unsigned(in.size());
    cudaDeviceProp prop{};
    CK(cudaGetDeviceProperties(&prop, 0));
    std::printf("device: %s, SMs %d, cc %d.%d\n", prop.name,
                prop.multiProcessorCount, prop.major, prop.minor);
    CK(cudaMemcpyToSymbol(gParams, &params, sizeof(Params)));
    KerrReferenceRayInputV2* dIn = nullptr;
    KerrReferenceRayOutputV2* dOut = nullptr;
    CK(cudaMalloc(&dIn, n * sizeof(*dIn)));
    CK(cudaMalloc(&dOut, n * sizeof(*dOut)));
    CK(cudaMemcpy(dIn, in.data(), n * sizeof(*dIn), cudaMemcpyHostToDevice));
    unsigned grid = (n + block - 1) / block;
    trace_kernel<<<grid, block>>>(dIn, dOut, n);  // warm-up
    CK(cudaGetLastError());
    CK(cudaDeviceSynchronize());
    cudaEvent_t a, b;
    CK(cudaEventCreate(&a));
    CK(cudaEventCreate(&b));
    double best = 1e30;
    for (int r = 0; r < repeat; ++r) {
        CK(cudaMemset(dOut, 0, n * sizeof(*dOut)));
        CK(cudaEventRecord(a));
        trace_kernel<<<grid, block>>>(dIn, dOut, n);
        CK(cudaEventRecord(b));
        CK(cudaEventSynchronize(b));
        CK(cudaGetLastError());
        float ms = 0.0f;
        CK(cudaEventElapsedTime(&ms, a, b));
        std::printf("run %d: %.3f ms\n", r, ms);
        if (ms * 1e-3 < best) best = ms * 1e-3;
    }
    CK(cudaMemcpy(out.data(), dOut, n * sizeof(*dOut), cudaMemcpyDeviceToHost));
    CK(cudaFree(dIn));
    CK(cudaFree(dOut));
    return best;
}
#else
static double run(const Params& params, const std::vector<KerrReferenceRayInputV2>& in,
                  std::vector<KerrReferenceRayOutputV2>& out, int repeat, int threads) {
    unsigned n = unsigned(in.size());
    if (threads <= 0) threads = int(std::thread::hardware_concurrency());
    std::printf("device: CPU, %d threads\n", threads);
    double best = 1e30;
    for (int r = 0; r < repeat; ++r) {
        std::memset(out.data(), 0, n * sizeof(out[0]));
        std::atomic<unsigned> next{0};
        double t0 = now_s();
        std::vector<std::thread> pool;
        for (int t = 0; t < threads; ++t) {
            pool.emplace_back([&] {
                for (;;) {
                    unsigned begin = next.fetch_add(64);
                    if (begin >= n) break;
                    unsigned end = begin + 64 < n ? begin + 64 : n;
                    for (unsigned g = begin; g < end; ++g)
                        bhm::traceKerrReferenceCorpusV2(params, in.data(), out.data(), g);
                }
            });
        }
        for (auto& th : pool) th.join();
        double dt = now_s() - t0;
        std::printf("run %d: %.3f ms\n", r, dt * 1e3);
        if (dt < best) best = dt;
    }
    return best;
}
#endif

int main(int argc, char** argv) {
    if (argc < 4) {
        std::fprintf(stderr, "usage: %s PARAMS INPUTS OUTPUTS [--repeat N] [--threads N|--block N]\n", argv[0]);
        return 2;
    }
    int repeat = 3;
    int knob = 0;
#if defined(__CUDACC__)
    knob = 64;
#endif
    for (int i = 4; i + 1 < argc; i += 2) {
        std::string flag = argv[i];
        if (flag == "--repeat") repeat = std::atoi(argv[i + 1]);
        else if (flag == "--threads" || flag == "--block") knob = std::atoi(argv[i + 1]);
    }
    std::vector<unsigned char> p = read_file(argv[1]);
    std::vector<unsigned char> raw = read_file(argv[2]);
    if (p.size() != sizeof(Params)) { std::fprintf(stderr, "params size %zu\n", p.size()); return 2; }
    if (raw.empty() || raw.size() % sizeof(KerrReferenceRayInputV2) != 0) {
        std::fprintf(stderr, "input size %zu not a multiple of 96\n", raw.size()); return 2;
    }
    Params params;
    std::memcpy(&params, p.data(), sizeof(Params));
    std::vector<KerrReferenceRayInputV2> in(raw.size() / sizeof(KerrReferenceRayInputV2));
    std::memcpy(in.data(), raw.data(), raw.size());
    std::vector<KerrReferenceRayOutputV2> out(in.size());
    double best = run(params, in, out, repeat, knob);
    FILE* f = std::fopen(argv[3], "wb");
    if (!f || std::fwrite(out.data(), sizeof(out[0]), out.size(), f) != out.size()) {
        std::fprintf(stderr, "cannot write %s\n", argv[3]); return 2;
    }
    std::fclose(f);
    unsigned long long steps = 0;
    for (const auto& o : out) steps += o.counts.x + o.counts.y;
    std::printf("rays %zu, best %.3f ms, %.2f Mrays/s, %.1f M steps/s\n", in.size(),
                best * 1e3, in.size() / best / 1e6, steps / best / 1e6);
    return 0;
}
