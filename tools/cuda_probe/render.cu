// Replays one frame's trace (renderBHClassicGlobal) and collision->linear
// (composeLinearRGB) stages on the CPU or an NVIDIA GPU, from the inputs the
// app captured with BH_DUMP_TRACE_IO, and writes the same collisions.bin and
// linear.bin the Metal run produced.  linear.bin feeds the app's
// --compose-hdr-in for the interpreter/camera stages on the Mac.
//
// The function constants are compile-time macros (see function_constants.json
// in the capture; run_on_gpu.sh / make_render_bundle.sh pass them as -D).
//
// CPU:  clang++ -std=c++17 -O2 -ffp-contract=off -x c++ render.cu -I . -I gen -o render_cpu
// CUDA: nvcc -std=c++17 -O3 -arch=native --expt-relaxed-constexpr render.cu -I . -I gen -o render_cuda
//
// With compose_params_presolve.bin + compose_solve_params.bin in the capture
// (captures since the capture-only mode), the cloud statistics pass
// (composeCloudHist + composeSolveCloudStats) also runs here, as in the app's
// full-frame GPU compose; otherwise the solved compose_params.bin is used.
//
// usage: render CAPTURE_DIR OUT_DIR [--repeat N] [--threads N] [--block WxH] [--video 1]
//   --video 1: one run without warm-up, write linear.bin only.
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <string>
#include <thread>
#include <vector>

#include "msl_shim.h"

namespace bhm {
namespace trace {
#include "trace_generated.h"
}  // namespace trace
namespace compose {
#include "compose_generated.h"
}  // namespace compose
}  // namespace bhm

using TParams = bhm::trace::Params;
using CParams = bhm::compose::Params;
using Collision = bhm::trace::CollisionInfo;
using ComposeParams = bhm::compose::ComposeParams;
using Observer = bhm::trace::ObserverStateV1;
using Units = bhm::trace::GRMHDPhysicalUnitsV1;
using Grid = bhm::trace::GRMHDNativeGridV1;
using SolveParams = bhm::compose::ComposeSolveParams;
using SolveResult = bhm::compose::ComposeSolveResult;

static_assert(sizeof(TParams) == 768 && sizeof(CParams) == 768, "PackedParams ABI");
static_assert(sizeof(Collision) == 64, "CollisionInfo ABI");
static_assert(sizeof(bhm::compose::CollisionInfo) == 64, "CollisionInfo ABI");

static std::vector<unsigned char> read_file(const std::string& path, size_t expect = 0) {
    FILE* f = std::fopen(path.c_str(), "rb");
    if (!f) { std::fprintf(stderr, "cannot open %s\n", path.c_str()); std::exit(2); }
    std::fseek(f, 0, SEEK_END);
    long size = std::ftell(f);
    std::fseek(f, 0, SEEK_SET);
    std::vector<unsigned char> data(size_t(size > 0 ? size : 0));
    if (size > 0 && std::fread(data.data(), 1, data.size(), f) != data.size()) {
        std::fprintf(stderr, "short read %s\n", path.c_str()); std::exit(2);
    }
    std::fclose(f);
    if (expect && data.size() != expect) {
        std::fprintf(stderr, "%s: %zu bytes, expected %zu\n", path.c_str(), data.size(), expect);
        std::exit(2);
    }
    return data;
}

template <typename T> static T load(const std::string& path) {
    std::vector<unsigned char> raw = read_file(path, sizeof(T));
    T value;
    std::memcpy(&value, raw.data(), sizeof(T));
    return value;
}

static void write_file(const std::string& path, const void* data, size_t bytes) {
    FILE* f = std::fopen(path.c_str(), "wb");
    if (!f || std::fwrite(data, 1, bytes, f) != bytes) {
        std::fprintf(stderr, "cannot write %s\n", path.c_str()); std::exit(2);
    }
    std::fclose(f);
}

static bool exists(const std::string& path) {
    FILE* f = std::fopen(path.c_str(), "rb");
    if (f) std::fclose(f);
    return f != nullptr;
}

static double now_s() {
    using clock = std::chrono::steady_clock;
    return std::chrono::duration<double>(clock::now().time_since_epoch()).count();
}

struct Frame {
    TParams P;
    CParams PC;
    ComposeParams C;
    Observer O;
    Units U;
    Grid N;
    SolveParams S;
    bool solveCloud = false;
    bool video = false;
    unsigned width, height, count;
};

#if defined(__CUDACC__)
#include <cuda_runtime.h>
#define CK(x) do { cudaError_t e_ = (x); if (e_ != cudaSuccess) { \
    std::fprintf(stderr, "CUDA %s: %s\n", #x, cudaGetErrorString(e_)); std::exit(3); } } while (0)

__constant__ TParams gP;
__constant__ CParams gPC;
__constant__ ComposeParams gC;
__constant__ Observer gO;
__constant__ Units gU;
__constant__ Grid gN;

__global__ void trace_kernel(Collision* out) {
    bhm::uint2 gid(blockIdx.x * blockDim.x + threadIdx.x, blockIdx.y * blockDim.y + threadIdx.y);
    bhm::trace::renderBHClassicGlobal(gP, out, gO, gU, gN,
        bhm::texture2d<float>(), bhm::texture3d<float>(), bhm::texture3d<float>(), gid);
}

__global__ void cloud_hist_kernel(const Collision* in, bhm::atomic_uint* hist, unsigned count) {
    unsigned gid = blockIdx.x * blockDim.x + threadIdx.x;
    if (gid < count)
        bhm::compose::composeCloudHist(gPC, gC,
            reinterpret_cast<const bhm::compose::CollisionInfo*>(in), hist, gid);
}

__global__ void cloud_solve_kernel(SolveParams S, const bhm::atomic_uint* hist,
                                   ComposeParams* ioC, SolveResult* outR) {
    bhm::compose::composeSolveCloudStats(S, hist, ioC, outR, 0u);
}

__global__ void compose_kernel(const Collision* in, bhm::float4* out, unsigned count) {
    unsigned gid = blockIdx.x * blockDim.x + threadIdx.x;
    if (gid < count)
        bhm::compose::composeLinearRGB(gPC, gC,
            reinterpret_cast<const bhm::compose::CollisionInfo*>(in), out, gid);
}

static void run(Frame& f, std::vector<Collision>& col, std::vector<bhm::float4>& lin,
                int repeat, int bx, int by) {
    cudaDeviceProp prop{};
    CK(cudaGetDeviceProperties(&prop, 0));
    std::printf("device: %s, SMs %d, cc %d.%d\n", prop.name, prop.multiProcessorCount,
                prop.major, prop.minor);
    // The trace kernel recurses through deep call chains; give it room.
    CK(cudaDeviceSetLimit(cudaLimitStackSize, 16384));
    CK(cudaMemcpyToSymbol(gP, &f.P, sizeof(f.P)));
    CK(cudaMemcpyToSymbol(gPC, &f.PC, sizeof(f.PC)));
    CK(cudaMemcpyToSymbol(gC, &f.C, sizeof(f.C)));
    CK(cudaMemcpyToSymbol(gO, &f.O, sizeof(f.O)));
    CK(cudaMemcpyToSymbol(gU, &f.U, sizeof(f.U)));
    CK(cudaMemcpyToSymbol(gN, &f.N, sizeof(f.N)));
    Collision* dCol = nullptr;
    bhm::float4* dLin = nullptr;
    CK(cudaMalloc(&dCol, f.count * sizeof(Collision)));
    CK(cudaMalloc(&dLin, f.count * sizeof(bhm::float4)));
    const unsigned bins = f.C.cloudBins > 0u ? f.C.cloudBins : 1u;
    bhm::atomic_uint* dHist = nullptr;
    ComposeParams* dC = nullptr;
    SolveResult* dR = nullptr;
    CK(cudaMalloc(&dHist, bins * sizeof(bhm::atomic_uint)));
    CK(cudaMalloc(&dC, sizeof(ComposeParams)));
    CK(cudaMalloc(&dR, sizeof(SolveResult)));
    const ComposeParams presolve = f.C;
    dim3 block(bx, by);
    dim3 grid((f.width + bx - 1) / bx, (f.height + by - 1) / by);
    unsigned cb = 256, cg = (f.count + cb - 1) / cb;
    cudaEvent_t a, b, c;
    CK(cudaEventCreate(&a)); CK(cudaEventCreate(&b)); CK(cudaEventCreate(&c));
    double bestTrace = 1e30, bestCompose = 1e30;
    for (int r = f.video ? 0 : -1; r < repeat; ++r) {  // r = -1 is the warm-up
        CK(cudaMemset(dCol, 0, f.count * sizeof(Collision)));
        CK(cudaMemcpyToSymbol(gC, &presolve, sizeof(presolve)));
        CK(cudaEventRecord(a));
        trace_kernel<<<grid, block>>>(dCol);
        CK(cudaEventRecord(b));
        if (f.solveCloud) {
            CK(cudaMemset(dHist, 0, bins * sizeof(bhm::atomic_uint)));
            CK(cudaMemset(dR, 0, sizeof(SolveResult)));
            CK(cudaMemcpy(dC, &presolve, sizeof(presolve), cudaMemcpyHostToDevice));
            cloud_hist_kernel<<<cg, cb>>>(dCol, dHist, f.count);
            cloud_solve_kernel<<<1, 1>>>(f.S, dHist, dC, dR);
            CK(cudaMemcpyToSymbol(gC, dC, sizeof(ComposeParams), 0, cudaMemcpyDeviceToDevice));
        }
        compose_kernel<<<cg, cb>>>(dCol, dLin, f.count);
        CK(cudaEventRecord(c));
        CK(cudaEventSynchronize(c));
        CK(cudaGetLastError());
        float t1 = 0, t2 = 0;
        CK(cudaEventElapsedTime(&t1, a, b));
        CK(cudaEventElapsedTime(&t2, b, c));
        if (r >= 0) {
            std::printf("run %d: trace %.3f ms, collision->linear %.3f ms\n", r, t1, t2);
            if (t1 < bestTrace) bestTrace = t1;
            if (t2 < bestCompose) bestCompose = t2;
        }
    }
    if (!col.empty())
        CK(cudaMemcpy(col.data(), dCol, f.count * sizeof(Collision), cudaMemcpyDeviceToHost));
    CK(cudaMemcpy(lin.data(), dLin, f.count * sizeof(bhm::float4), cudaMemcpyDeviceToHost));
    if (f.solveCloud) CK(cudaMemcpy(&f.C, dC, sizeof(ComposeParams), cudaMemcpyDeviceToHost));
    CK(cudaFree(dCol)); CK(cudaFree(dLin)); CK(cudaFree(dHist)); CK(cudaFree(dC)); CK(cudaFree(dR));
    std::printf("best: trace %.3f ms, collision->linear %.3f ms (%ux%u, block %dx%d)\n",
                bestTrace, bestCompose, f.width, f.height, bx, by);
}
#else
static void run(Frame& f, std::vector<Collision>& col, std::vector<bhm::float4>& lin,
                int repeat, int threads, int) {
    if (threads <= 0) threads = int(std::thread::hardware_concurrency());
    std::printf("device: CPU, %d threads\n", threads);
    auto parallel_rows = [&](auto&& body) {
        std::atomic<unsigned> next{0};
        std::vector<std::thread> pool;
        for (int t = 0; t < threads; ++t)
            pool.emplace_back([&] {
                for (unsigned y; (y = next.fetch_add(1)) < f.height;) body(y);
            });
        for (auto& th : pool) th.join();
    };
    if (col.empty()) col.resize(f.count);
    const ComposeParams presolve = f.C;
    const unsigned bins = f.C.cloudBins > 0u ? f.C.cloudBins : 1u;
    std::vector<bhm::atomic_uint> hist(bins);
    double bestTrace = 1e30, bestCompose = 1e30;
    for (int r = 0; r < repeat; ++r) {
        f.C = presolve;
        double t0 = now_s();
        parallel_rows([&](unsigned y) {
            for (unsigned x = 0; x < f.width; ++x)
                bhm::trace::renderBHClassicGlobal(f.P, col.data(), f.O, f.U, f.N,
                    bhm::texture2d<float>(), bhm::texture3d<float>(), bhm::texture3d<float>(),
                    bhm::uint2(x, y));
        });
        double t1 = now_s();
        if (f.solveCloud) {
            for (auto& h : hist) h.v = 0u;
            parallel_rows([&](unsigned y) {
                for (unsigned x = 0; x < f.width; ++x)
                    bhm::compose::composeCloudHist(f.PC, f.C,
                        reinterpret_cast<const bhm::compose::CollisionInfo*>(col.data()),
                        hist.data(), y * f.width + x);
            });
            SolveResult R{};
            bhm::compose::composeSolveCloudStats(f.S, hist.data(), &f.C, &R, 0u);
        }
        parallel_rows([&](unsigned y) {
            for (unsigned x = 0; x < f.width; ++x)
                bhm::compose::composeLinearRGB(f.PC, f.C,
                    reinterpret_cast<const bhm::compose::CollisionInfo*>(col.data()),
                    lin.data(), y * f.width + x);
        });
        double t2 = now_s();
        std::printf("run %d: trace %.3f ms, collision->linear %.3f ms\n", r,
                    (t1 - t0) * 1e3, (t2 - t1) * 1e3);
        if (t1 - t0 < bestTrace) bestTrace = t1 - t0;
        if (t2 - t1 < bestCompose) bestCompose = t2 - t1;
    }
    std::printf("best: trace %.3f ms, collision->linear %.3f ms (%ux%u)\n",
                bestTrace * 1e3, bestCompose * 1e3, f.width, f.height);
}
#endif

int main(int argc, char** argv) {
    if (argc < 3) {
        std::fprintf(stderr, "usage: %s CAPTURE_DIR OUT_DIR [--repeat N] [--threads N|--block WxH]\n", argv[0]);
        return 2;
    }
    std::string in = argv[1], out = argv[2];
    int repeat = 3, knobA = 0, knobB = 0;
    bool video = false;
#if defined(__CUDACC__)
    knobA = 8; knobB = 8;
#endif
    for (int i = 3; i + 1 < argc; i += 2) {
        std::string flag = argv[i];
        if (flag == "--repeat") repeat = std::atoi(argv[i + 1]);
        else if (flag == "--threads") knobA = std::atoi(argv[i + 1]);
        else if (flag == "--block") std::sscanf(argv[i + 1], "%dx%d", &knobA, &knobB);
        else if (flag == "--video") video = std::atoi(argv[i + 1]) != 0;
    }
    Frame f;
    f.video = video;
    if (video) repeat = 1;
    // The trace runs the whole frame in one dispatch: the full-frame
    // PackedParams differ from the app's per-tile copies only in
    // width/height/offsetX/offsetY (checked by make_render_bundle.sh).
    f.P = load<TParams>(in + "/compose_base_params.bin");
    f.PC = load<CParams>(in + "/compose_base_params.bin");
    const bool haveSolved = exists(in + "/compose_params.bin");
    f.solveCloud = exists(in + "/compose_params_presolve.bin");
    if (f.solveCloud) {
        f.C = load<ComposeParams>(in + "/compose_params_presolve.bin");
        f.S = load<SolveParams>(in + "/compose_solve_params.bin");
    } else if (haveSolved) {
        f.C = load<ComposeParams>(in + "/compose_params.bin");
    } else {
        std::fprintf(stderr, "capture has neither compose_params.bin nor compose_params_presolve.bin\n");
        return 2;
    }
    f.O = load<Observer>(in + "/observer_state.bin");
    f.U = load<Units>(in + "/grmhd_units.bin");
    f.N = load<Grid>(in + "/grmhd_grid.bin");
    f.width = f.P.fullWidth;
    f.height = f.P.fullHeight;
    f.count = f.width * f.height;
    if (f.P.width != f.width || f.P.height != f.height || f.P.offsetX || f.P.offsetY) {
        std::fprintf(stderr, "compose_base_params is not a full-frame PackedParams\n");
        return 2;
    }
    if (f.C.tileWidth != f.width || f.C.tileHeight != f.height ||
        f.C.srcOffsetX || f.C.srcOffsetY || f.C.fullInputWidth != f.width) {
        std::fprintf(stderr, "compose_params is not a full-frame ComposeParams\n");
        return 2;
    }
    std::vector<Collision> col(video ? 0 : f.count);
    std::vector<bhm::float4> lin(f.count);
    run(f, col, lin, repeat, knobA, knobB);
    if (f.solveCloud) {
        std::printf("cloud solve: q10 %.9g invSpan %.9g\n", f.C.cloudQ10, f.C.cloudInvSpan);
        if (haveSolved) {
            ComposeParams ref = load<ComposeParams>(in + "/compose_params.bin");
            // The solve picks histogram bins; a few records whose cloud value
            // sits on a bin edge can move the quantile by one bin.
            const float bin = 1.0f / float((f.C.cloudBins > 1u ? f.C.cloudBins : 2u) - 1u);
            const float q90 = f.C.cloudQ10 + 1.0f / f.C.cloudInvSpan;
            const float refQ90 = ref.cloudQ10 + 1.0f / ref.cloudInvSpan;
            std::printf("cloud solve vs Metal: q10 %.9g invSpan %.9g -> q10 %+.1f bins, q90 %+.1f bins (bins %u)\n",
                        ref.cloudQ10, ref.cloudInvSpan, (f.C.cloudQ10 - ref.cloudQ10) / bin,
                        (q90 - refQ90) / bin, f.C.cloudBins);
        }
    }
    if (!video)
        write_file(out + "/collisions.bin", col.data(), col.size() * sizeof(Collision));
    write_file(out + "/linear.bin", lin.data(), lin.size() * sizeof(bhm::float4));
    if (!video) {
        unsigned hits = 0;
        for (const auto& c : col) hits += c.hit != 0u;
        std::printf("frame %ux%u, disk hits %u\n", f.width, f.height, hits);
    }
    return 0;
}
