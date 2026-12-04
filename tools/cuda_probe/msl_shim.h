// Minimal Metal Shading Language compatibility layer for code produced by
// extract_msl.py.  It provides only what the extracted kernel uses: Metal's
// vector types with Metal's buffer layout (float3 occupies 16 bytes), the
// scalar/vector math builtins, and function-constant values.
//
// The same header compiles as host C++ (clang++/g++) and as CUDA device code
// (nvcc).  Math maps to single-precision IEEE functions on both sides, so no
// expression is silently promoted to double.
#pragma once

#include <cmath>
#include <cstdint>

// BH_FN_NOINLINE mirrors the Metal source's noinline attributes (they exist
// to bound code size; keep the same structure on every backend).
#if defined(__CUDACC__)
#define BH_FN __device__ inline
#define BH_FN_NOINLINE __device__ __noinline__
#define BH_HD __host__ __device__ __forceinline__
#else
#define BH_FN static inline
#define BH_FN_NOINLINE static __attribute__((noinline))
#define BH_HD inline
#endif

#define BH_CONST static constexpr

// Function constants (Metal FC indices 0..6).  Defaults match the reference
// corpus runner: Kerr metric, all optional modes off.
#ifndef BH_FC_0
#define BH_FC_0 1
#endif
#ifndef BH_FC_1
#define BH_FC_1 0u
#endif
#ifndef BH_FC_2
#define BH_FC_2 0u
#endif
#ifndef BH_FC_3
#define BH_FC_3 0u
#endif
#ifndef BH_FC_4
#define BH_FC_4 0u
#endif
#ifndef BH_FC_5
#define BH_FC_5 0u
#endif
#ifndef BH_FC_6
#define BH_FC_6 0u
#endif

namespace bhm {

typedef unsigned int uint;

struct bool4 {
    bool x, y, z, w;
};

struct alignas(8) float2 {
    float x, y;
    float2() = default;
    BH_HD float2(float a, float b) : x(a), y(b) {}
};

struct alignas(16) float3 {
    float x, y, z, _pad;
    float3() = default;
    BH_HD explicit float3(float s) : x(s), y(s), z(s), _pad(0) {}
    BH_HD float3(float a, float b, float c) : x(a), y(b), z(c), _pad(0) {}
    BH_HD float2 xy() const { return float2(x, y); }
};

struct alignas(16) float4 {
    float x, y, z, w;
    float4() = default;
    BH_HD explicit float4(float s) : x(s), y(s), z(s), w(s) {}
    BH_HD float4(float a, float b, float c, float d) : x(a), y(b), z(c), w(d) {}
    BH_HD float4(float3 v, float d) : x(v.x), y(v.y), z(v.z), w(d) {}
    BH_HD float3 xyz() const { return float3(x, y, z); }
};

struct alignas(16) uint4 {
    uint x, y, z, w;
    uint4() = default;
    BH_HD explicit uint4(uint s) : x(s), y(s), z(s), w(s) {}
    BH_HD uint4(uint a, uint b, uint c, uint d) : x(a), y(b), z(c), w(d) {}
};

// Trivial default constructors (uninitialized, as in MSL) keep Params
// trivially constructible, which CUDA __constant__ storage requires.
static_assert(sizeof(float3) == 16 && alignof(float3) == 16, "Metal float3 layout");
static_assert(sizeof(float4) == 16 && sizeof(uint4) == 16, "Metal vec4 layout");

// ---- float3 arithmetic -------------------------------------------------
#define BH_V3_BINOP(op)                                                        \
    BH_HD float3 operator op(float3 a, float3 b) {                            \
        return float3(a.x op b.x, a.y op b.y, a.z op b.z);                    \
    }                                                                          \
    BH_HD float3 operator op(float3 a, float s) {                             \
        return float3(a.x op s, a.y op s, a.z op s);                          \
    }                                                                          \
    BH_HD float3 operator op(float s, float3 a) {                             \
        return float3(s op a.x, s op a.y, s op a.z);                          \
    }
BH_V3_BINOP(+)
BH_V3_BINOP(-)
BH_V3_BINOP(*)
BH_V3_BINOP(/)
#undef BH_V3_BINOP
BH_HD float3 operator-(float3 a) { return float3(-a.x, -a.y, -a.z); }

// ---- float4 arithmetic -------------------------------------------------
#define BH_V4_BINOP(op)                                                        \
    BH_HD float4 operator op(float4 a, float4 b) {                            \
        return float4(a.x op b.x, a.y op b.y, a.z op b.z, a.w op b.w);        \
    }                                                                          \
    BH_HD float4 operator op(float4 a, float s) {                             \
        return float4(a.x op s, a.y op s, a.z op s, a.w op s);                \
    }                                                                          \
    BH_HD float4 operator op(float s, float4 a) {                             \
        return float4(s op a.x, s op a.y, s op a.z, s op a.w);                \
    }
BH_V4_BINOP(+)
BH_V4_BINOP(-)
BH_V4_BINOP(*)
BH_V4_BINOP(/)
#undef BH_V4_BINOP
BH_HD float4 operator-(float4 a) { return float4(-a.x, -a.y, -a.z, -a.w); }

// ---- scalar math (single precision on both host and device) ------------
BH_HD float sqrt(float x) { return ::sqrtf(x); }
BH_HD float sin(float x) { return ::sinf(x); }
BH_HD float cos(float x) { return ::cosf(x); }
BH_HD float pow(float x, float y) { return ::powf(x, y); }
BH_HD float fmod(float x, float y) { return ::fmodf(x, y); }
BH_HD float fma(float a, float b, float c) { return ::fmaf(a, b, c); }
BH_HD float abs(float x) { return ::fabsf(x); }
BH_HD int abs(int x) { return x < 0 ? -x : x; }
BH_HD float max(float a, float b) { return ::fmaxf(a, b); }
BH_HD float min(float a, float b) { return ::fminf(a, b); }
BH_HD int max(int a, int b) { return a > b ? a : b; }
BH_HD int min(int a, int b) { return a < b ? a : b; }
BH_HD uint max(uint a, uint b) { return a > b ? a : b; }
BH_HD uint min(uint a, uint b) { return a < b ? a : b; }
BH_HD float clamp(float x, float lo, float hi) { return min(max(x, lo), hi); }
BH_HD float mix(float a, float b, float t) { return a + (b - a) * t; }
BH_HD float3 mix(float3 a, float3 b, float t) { return a + (b - a) * t; }
#if defined(__CUDACC__)
BH_HD bool isfinite(float x) { return ::isfinite(x); }
BH_HD bool isnan(float x) { return ::isnan(x); }
#else
BH_HD bool isfinite(float x) { return std::isfinite(x); }
BH_HD bool isnan(float x) { return std::isnan(x); }
#endif
BH_HD bool4 isfinite(float4 v) {
    return bool4{isfinite(v.x), isfinite(v.y), isfinite(v.z), isfinite(v.w)};
}
BH_HD float smoothstep(float e0, float e1, float x) {
    float t = clamp((x - e0) / (e1 - e0), 0.0f, 1.0f);
    return t * t * (3.0f - 2.0f * t);
}
BH_HD float length(float2 v) { return sqrt(v.x * v.x + v.y * v.y); }
BH_HD float length(float3 v) { return sqrt(v.x * v.x + v.y * v.y + v.z * v.z); }
BH_HD float dot(float3 a, float3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
BH_HD bool all(bool4 v) { return v.x && v.y && v.z && v.w; }
BH_HD bool any(bool4 v) { return v.x || v.y || v.z || v.w; }

}  // namespace bhm
