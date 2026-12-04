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
// usage: render CAPTURE_DIR OUT_DIR [--repeat N] [--threads N] [--block WxH]
#include <atomic>
#include <chrono>
#include <cstdio>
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

__global__ void compose_kernel(const Collision* in, bhm::float4* out, unsigned count) {
    unsigned gid = blockIdx.x * blockDim.x + threadIdx.x;
    if (gid < count)
        bhm::compose::composeLinearRGB(gPC, gC,
            reinterpret_cast<const bhm::compose::CollisionInfo*>(in), out, gid);
}

static void run(const Frame& f, std::vector<Collision>& col, std::vector<bhm::float4>& lin,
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
    dim3 block(bx, by);
    dim3 grid((f.width + bx - 1) / bx, (f.height + by - 1) / by);
    unsigned cb = 256, cg = (f.count + cb - 1) / cb;
    cudaEvent_t a, b, c;
    CK(cudaEventCreate(&a)); CK(cudaEventCreate(&b)); CK(cudaEventCreate(&c));
    double bestTrace = 1e30, bestCompose = 1e30;
    for (int r = -1; r < repeat; ++r) {  // r = -1 is the warm-up
        CK(cudaMemset(dCol, 0, f.count * sizeof(Collision)));
        CK(cudaEventRecord(a));
        trace_kernel<<<grid, block>>>(dCol);
        CK(cudaEventRecord(b));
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
    CK(cudaMemcpy(col.data(), dCol, f.count * sizeof(Collision), cudaMemcpyDeviceToHost));
    CK(cudaMemcpy(lin.data(), dLin, f.count * sizeof(bhm::float4), cudaMemcpyDeviceToHost));
    std::printf("best: trace %.3f ms, collision->linear %.3f ms (%ux%u, block %dx%d)\n",
                bestTrace, bestCompose, f.width, f.height, bx, by);
}
#else
static void run(const Frame& f, std::vector<Collision>& col, std::vector<bhm::float4>& lin,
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
    double bestTrace = 1e30, bestCompose = 1e30;
    for (int r = 0; r < repeat; ++r) {
        double t0 = now_s();
        parallel_rows([&](unsigned y) {
            for (unsigned x = 0; x < f.width; ++x)
                bhm::trace::renderBHClassicGlobal(f.P, col.data(), f.O, f.U, f.N,
                    bhm::texture2d<float>(), bhm::texture3d<float>(), bhm::texture3d<float>(),
                    bhm::uint2(x, y));
        });
        double t1 = now_s();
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
#if defined(__CUDACC__)
    knobA = 8; knobB = 8;
#endif
    for (int i = 3; i + 1 < argc; i += 2) {
        std::string flag = argv[i];
        if (flag == "--repeat") repeat = std::atoi(argv[i + 1]);
        else if (flag == "--threads") knobA = std::atoi(argv[i + 1]);
        else if (flag == "--block") std::sscanf(argv[i + 1], "%dx%d", &knobA, &knobB);
    }
    Frame f;
    // The trace runs the whole frame in one dispatch: the full-frame
    // PackedParams differ from the app's per-tile copies only in
    // width/height/offsetX/offsetY (checked by make_render_bundle.sh).
    f.P = load<TParams>(in + "/compose_base_params.bin");
    f.PC = load<CParams>(in + "/compose_base_params.bin");
    f.C = load<ComposeParams>(in + "/compose_params.bin");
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
    std::vector<Collision> col(f.count);
    std::vector<bhm::float4> lin(f.count);
    run(f, col, lin, repeat, knobA, knobB);
    write_file(out + "/collisions.bin", col.data(), col.size() * sizeof(Collision));
    write_file(out + "/linear.bin", lin.data(), lin.size() * sizeof(bhm::float4));
    unsigned hits = 0;
    for (const auto& c : col) hits += c.hit != 0u;
    std::printf("frame %ux%u, disk hits %u\n", f.width, f.height, hits);
    return 0;
}
