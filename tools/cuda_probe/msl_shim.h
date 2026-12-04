// Metal Shading Language compatibility layer for code produced by
// extract_msl.py.  Provides Metal's vector types with Metal's buffer layout
// (3-component vectors occupy 4 lanes), the scalar/vector builtins the
// extracted kernels call, and inert texture/sampler types.
//
// The same header compiles as host C++ (clang++/g++) and as CUDA device code
// (nvcc --expt-relaxed-constexpr).  Math maps to single-precision IEEE
// functions on both sides, so no expression is silently promoted to double.
#pragma once

#include <cfloat>
#include <cmath>
#include <cstdint>
#include <cstring>

// Metal supplies this single-precision constant through metal_stdlib.
#ifndef M_PI_F
#define M_PI_F 3.14159265358979323846f
#endif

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

#if defined(__CUDACC__)
#define BH_CONST static __device__ constexpr
#else
#define BH_CONST static constexpr
#endif

// Function constants (Metal FC indices 0..6).  Override with -DBH_FC_n=...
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
typedef unsigned char uchar;
typedef unsigned short ushort;
typedef unsigned long long ulong;

template <typename T> struct bh_id { typedef T type; };

// ---- vectors ----------------------------------------------------------
template <typename T, int N> struct vec;

template <typename T> struct alignas(2 * sizeof(T)) vec<T, 2> {
    T x, y;
    vec() = default;
    BH_HD constexpr explicit vec(T s) : x(s), y(s) {}
    BH_HD constexpr vec(T a, T b) : x(a), y(b) {}
    template <typename U> BH_HD constexpr explicit vec(vec<U, 2> v) : x(T(v.x)), y(T(v.y)) {}
    BH_HD T& operator[](int i) { return (&x)[i]; }
    BH_HD T operator[](int i) const { return (&x)[i]; }
    BH_HD vec<T, 2> xy() const { return vec<T, 2>(x, y); }
    BH_HD vec<T, 2> yx() const { return vec<T, 2>(y, x); }
};

template <typename T> struct alignas(4 * sizeof(T)) vec<T, 3> {
    T x, y, z;
    vec() = default;
    BH_HD constexpr explicit vec(T s) : x(s), y(s), z(s) {}
    BH_HD constexpr vec(T a, T b, T c) : x(a), y(b), z(c) {}
    BH_HD constexpr vec(vec<T, 2> ab, T c) : x(ab.x), y(ab.y), z(c) {}
    BH_HD constexpr vec(T a, vec<T, 2> bc) : x(a), y(bc.x), z(bc.y) {}
    template <typename U> BH_HD constexpr explicit vec(vec<U, 3> v) : x(T(v.x)), y(T(v.y)), z(T(v.z)) {}
    BH_HD T& operator[](int i) { return (&x)[i]; }
    BH_HD T operator[](int i) const { return (&x)[i]; }
    BH_HD vec<T, 2> xy() const { return vec<T, 2>(x, y); }
    BH_HD vec<T, 2> xz() const { return vec<T, 2>(x, z); }
    BH_HD vec<T, 2> yz() const { return vec<T, 2>(y, z); }
    BH_HD vec<T, 3> xyz() const { return *this; }
    BH_HD vec<T, 3> yzx() const { return vec<T, 3>(y, z, x); }
    BH_HD vec<T, 3> zxy() const { return vec<T, 3>(z, x, y); }
};

template <typename T> struct alignas(4 * sizeof(T)) vec<T, 4> {
    T x, y, z, w;
    vec() = default;
    BH_HD constexpr explicit vec(T s) : x(s), y(s), z(s), w(s) {}
    BH_HD constexpr vec(T a, T b, T c, T d) : x(a), y(b), z(c), w(d) {}
    BH_HD constexpr vec(vec<T, 3> v, T d) : x(v.x), y(v.y), z(v.z), w(d) {}
    BH_HD constexpr vec(T a, vec<T, 3> v) : x(a), y(v.x), z(v.y), w(v.z) {}
    BH_HD constexpr vec(vec<T, 2> ab, T c, T d) : x(ab.x), y(ab.y), z(c), w(d) {}
    BH_HD constexpr vec(vec<T, 2> ab, vec<T, 2> cd) : x(ab.x), y(ab.y), z(cd.x), w(cd.y) {}
    template <typename U> BH_HD constexpr explicit vec(vec<U, 4> v)
        : x(T(v.x)), y(T(v.y)), z(T(v.z)), w(T(v.w)) {}
    BH_HD T& operator[](int i) { return (&x)[i]; }
    BH_HD T operator[](int i) const { return (&x)[i]; }
    BH_HD vec<T, 2> xy() const { return vec<T, 2>(x, y); }
    BH_HD vec<T, 2> zw() const { return vec<T, 2>(z, w); }
    BH_HD vec<T, 3> xyz() const { return vec<T, 3>(x, y, z); }
    BH_HD vec<T, 3> yzw() const { return vec<T, 3>(y, z, w); }
    BH_HD vec<T, 4> xyzw() const { return *this; }
};

typedef vec<float, 2> float2;
typedef vec<float, 3> float3;
typedef vec<float, 4> float4;
typedef vec<int, 2> int2;
typedef vec<int, 3> int3;
typedef vec<int, 4> int4;
typedef vec<uint, 2> uint2;
typedef vec<uint, 3> uint3;
typedef vec<uint, 4> uint4;
typedef vec<bool, 2> bool2;
typedef vec<bool, 3> bool3;
typedef vec<bool, 4> bool4;

static_assert(sizeof(float2) == 8 && alignof(float2) == 8, "Metal float2 layout");
static_assert(sizeof(float3) == 16 && alignof(float3) == 16, "Metal float3 layout");
static_assert(sizeof(float4) == 16 && sizeof(uint4) == 16, "Metal vec4 layout");
static_assert(sizeof(uint3) == 16, "Metal uint3 layout");

#define BH_VEC_BINOP(op)                                                                 \
    template <typename T, int N> BH_HD vec<T, N> operator op(vec<T, N> a, vec<T, N> b) {  \
        vec<T, N> r;                                                                     \
        for (int i = 0; i < N; ++i) r[i] = a[i] op b[i];                                 \
        return r;                                                                        \
    }                                                                                    \
    template <typename T, int N>                                                         \
    BH_HD vec<T, N> operator op(vec<T, N> a, typename bh_id<T>::type s) {                 \
        vec<T, N> r;                                                                     \
        for (int i = 0; i < N; ++i) r[i] = a[i] op s;                                    \
        return r;                                                                        \
    }                                                                                    \
    template <typename T, int N>                                                         \
    BH_HD vec<T, N> operator op(typename bh_id<T>::type s, vec<T, N> a) {                 \
        vec<T, N> r;                                                                     \
        for (int i = 0; i < N; ++i) r[i] = s op a[i];                                    \
        return r;                                                                        \
    }                                                                                    \
    template <typename T, int N>                                                         \
    BH_HD vec<T, N>& operator op##=(vec<T, N>& a, vec<T, N> b) {                          \
        for (int i = 0; i < N; ++i) a[i] = a[i] op b[i];                                 \
        return a;                                                                        \
    }                                                                                    \
    template <typename T, int N>                                                         \
    BH_HD vec<T, N>& operator op##=(vec<T, N>& a, typename bh_id<T>::type s) {            \
        for (int i = 0; i < N; ++i) a[i] = a[i] op s;                                    \
        return a;                                                                        \
    }
BH_VEC_BINOP(+)
BH_VEC_BINOP(-)
BH_VEC_BINOP(*)
BH_VEC_BINOP(/)
#undef BH_VEC_BINOP

#define BH_VEC_INTOP(op)                                                                 \
    template <int N> BH_HD vec<uint, N> operator op(vec<uint, N> a, vec<uint, N> b) {     \
        for (int i = 0; i < N; ++i) a[i] = a[i] op b[i];                                 \
        return a;                                                                        \
    }                                                                                    \
    template <int N> BH_HD vec<uint, N> operator op(vec<uint, N> a, uint s) {             \
        for (int i = 0; i < N; ++i) a[i] = a[i] op s;                                    \
        return a;                                                                        \
    }
BH_VEC_INTOP(%)
BH_VEC_INTOP(&)
BH_VEC_INTOP(|)
BH_VEC_INTOP(^)
BH_VEC_INTOP(<<)
BH_VEC_INTOP(>>)
#undef BH_VEC_INTOP

template <typename T, int N> BH_HD vec<T, N> operator-(vec<T, N> a) {
    for (int i = 0; i < N; ++i) a[i] = -a[i];
    return a;
}

#define BH_VEC_CMP(op)                                                                   \
    template <typename T, int N> BH_HD vec<bool, N> operator op(vec<T, N> a, vec<T, N> b) { \
        vec<bool, N> r;                                                                  \
        for (int i = 0; i < N; ++i) r[i] = a[i] op b[i];                                 \
        return r;                                                                        \
    }                                                                                    \
    template <typename T, int N>                                                         \
    BH_HD vec<bool, N> operator op(vec<T, N> a, typename bh_id<T>::type s) {              \
        vec<bool, N> r;                                                                  \
        for (int i = 0; i < N; ++i) r[i] = a[i] op s;                                    \
        return r;                                                                        \
    }
BH_VEC_CMP(==)
BH_VEC_CMP(!=)
BH_VEC_CMP(<)
BH_VEC_CMP(<=)
BH_VEC_CMP(>)
BH_VEC_CMP(>=)
#undef BH_VEC_CMP

template <int N> BH_HD vec<bool, N> operator!(vec<bool, N> a) {
    for (int i = 0; i < N; ++i) a[i] = !a[i];
    return a;
}
template <int N> BH_HD bool all(vec<bool, N> v) {
    for (int i = 0; i < N; ++i) if (!v[i]) return false;
    return true;
}
template <int N> BH_HD bool any(vec<bool, N> v) {
    for (int i = 0; i < N; ++i) if (v[i]) return true;
    return false;
}

// ---- scalar math -------------------------------------------------------
BH_HD float sqrt(float x) { return ::sqrtf(x); }
BH_HD float rsqrt(float x) { return 1.0f / ::sqrtf(x); }
BH_HD float sin(float x) { return ::sinf(x); }
BH_HD float cos(float x) { return ::cosf(x); }
// MSL returns sin(x) and writes cos(x) through its second argument.
BH_HD float sincos(float x, float& cosine) {
#if defined(__CUDA_ARCH__)
    float sine;
    ::sincosf(x, &sine, &cosine);
    return sine;
#else
    cosine = ::cosf(x);
    return ::sinf(x);
#endif
}
BH_HD float tan(float x) { return ::tanf(x); }
BH_HD float asin(float x) { return ::asinf(x); }
BH_HD float acos(float x) { return ::acosf(x); }
BH_HD float atan(float x) { return ::atanf(x); }
BH_HD float atan2(float y, float x) { return ::atan2f(y, x); }
BH_HD float sinh(float x) { return ::sinhf(x); }
BH_HD float cosh(float x) { return ::coshf(x); }
BH_HD float tanh(float x) { return ::tanhf(x); }
BH_HD float exp(float x) { return ::expf(x); }
BH_HD float exp2(float x) { return ::exp2f(x); }
BH_HD float log(float x) { return ::logf(x); }
BH_HD float log2(float x) { return ::log2f(x); }
BH_HD float log10(float x) { return ::log10f(x); }
BH_HD float pow(float x, float y) { return ::powf(x, y); }
BH_HD float fmod(float x, float y) { return ::fmodf(x, y); }
BH_HD float fma(float a, float b, float c) { return ::fmaf(a, b, c); }
BH_HD float floor(float x) { return ::floorf(x); }
BH_HD float ceil(float x) { return ::ceilf(x); }
BH_HD float round(float x) { return ::roundf(x); }
BH_HD float trunc(float x) { return ::truncf(x); }
BH_HD float fract(float x) { return x - ::floorf(x); }
BH_HD float copysign(float x, float y) { return ::copysignf(x, y); }
BH_HD float nextafter(float x, float y) { return ::nextafterf(x, y); }
BH_HD float abs(float x) { return ::fabsf(x); }
BH_HD int abs(int x) { return x < 0 ? -x : x; }
BH_HD float max(float a, float b) { return ::fmaxf(a, b); }
BH_HD float min(float a, float b) { return ::fminf(a, b); }
BH_HD float fmax(float a, float b) { return ::fmaxf(a, b); }
BH_HD float fmin(float a, float b) { return ::fminf(a, b); }
BH_HD int max(int a, int b) { return a > b ? a : b; }
BH_HD int min(int a, int b) { return a < b ? a : b; }
BH_HD uint max(uint a, uint b) { return a > b ? a : b; }
BH_HD uint min(uint a, uint b) { return a < b ? a : b; }
BH_HD float clamp(float x, float lo, float hi) { return min(max(x, lo), hi); }
BH_HD int clamp(int x, int lo, int hi) { return min(max(x, lo), hi); }
BH_HD uint clamp(uint x, uint lo, uint hi) { return min(max(x, lo), hi); }
BH_HD float saturate(float x) { return clamp(x, 0.0f, 1.0f); }
BH_HD float mix(float a, float b, float t) { return a + (b - a) * t; }
BH_HD float sign(float x) { return x > 0.0f ? 1.0f : (x < 0.0f ? -1.0f : 0.0f); }
BH_HD float step(float edge, float x) { return x < edge ? 0.0f : 1.0f; }
BH_HD float smoothstep(float e0, float e1, float x) {
    float t = clamp((x - e0) / (e1 - e0), 0.0f, 1.0f);
    return t * t * (3.0f - 2.0f * t);
}
// Classification by bit pattern: identical on host and device, and immune
// to math-library macro differences between libc and the CUDA headers.
BH_HD uint bh_bits(float x) { uint u; memcpy(&u, &x, sizeof(u)); return u; }
BH_HD bool isfinite(float x) { return (bh_bits(x) & 0x7f800000u) != 0x7f800000u; }
BH_HD bool isnan(float x) { return (bh_bits(x) & 0x7fffffffu) > 0x7f800000u; }
BH_HD bool isinf(float x) { return (bh_bits(x) & 0x7fffffffu) == 0x7f800000u; }
BH_HD bool signbit(float x) { return (bh_bits(x) >> 31) != 0u; }
template <typename T> BH_HD T select(T a, T b, bool c) { return c ? b : a; }

// ---- vector math -------------------------------------------------------
#define BH_VEC_UNARY(fn)                                                  \
    template <int N> BH_HD vec<float, N> fn(vec<float, N> v) {            \
        for (int i = 0; i < N; ++i) v[i] = fn(v[i]);                      \
        return v;                                                         \
    }
BH_VEC_UNARY(sqrt) BH_VEC_UNARY(rsqrt) BH_VEC_UNARY(sin) BH_VEC_UNARY(cos)
BH_VEC_UNARY(exp) BH_VEC_UNARY(exp2) BH_VEC_UNARY(log) BH_VEC_UNARY(log2)
BH_VEC_UNARY(floor) BH_VEC_UNARY(ceil) BH_VEC_UNARY(round) BH_VEC_UNARY(trunc)
BH_VEC_UNARY(fract) BH_VEC_UNARY(abs) BH_VEC_UNARY(sign) BH_VEC_UNARY(saturate)
BH_VEC_UNARY(tanh)
#undef BH_VEC_UNARY

#define BH_VEC_BINARY(fn)                                                       \
    template <typename T, int N> BH_HD vec<T, N> fn(vec<T, N> a, vec<T, N> b) {  \
        for (int i = 0; i < N; ++i) a[i] = fn(a[i], b[i]);                      \
        return a;                                                               \
    }                                                                           \
    template <typename T, int N>                                                \
    BH_HD vec<T, N> fn(vec<T, N> a, typename bh_id<T>::type s) {                 \
        for (int i = 0; i < N; ++i) a[i] = fn(a[i], s);                         \
        return a;                                                               \
    }
BH_VEC_BINARY(max) BH_VEC_BINARY(min) BH_VEC_BINARY(pow) BH_VEC_BINARY(fmod)
BH_VEC_BINARY(atan2) BH_VEC_BINARY(copysign) BH_VEC_BINARY(step)
#undef BH_VEC_BINARY

template <typename T, int N> BH_HD vec<T, N> clamp(vec<T, N> x, vec<T, N> lo, vec<T, N> hi) {
    for (int i = 0; i < N; ++i) x[i] = clamp(x[i], lo[i], hi[i]);
    return x;
}
template <typename T, int N>
BH_HD vec<T, N> clamp(vec<T, N> x, typename bh_id<T>::type lo, typename bh_id<T>::type hi) {
    for (int i = 0; i < N; ++i) x[i] = clamp(x[i], lo, hi);
    return x;
}
template <int N> BH_HD vec<float, N> mix(vec<float, N> a, vec<float, N> b, float t) {
    return a + (b - a) * t;
}
template <int N> BH_HD vec<float, N> mix(vec<float, N> a, vec<float, N> b, vec<float, N> t) {
    return a + (b - a) * t;
}
template <int N> BH_HD vec<float, N> smoothstep(float e0, float e1, vec<float, N> x) {
    for (int i = 0; i < N; ++i) x[i] = smoothstep(e0, e1, x[i]);
    return x;
}
template <int N> BH_HD vec<float, N> fma(vec<float, N> a, vec<float, N> b, vec<float, N> c) {
    for (int i = 0; i < N; ++i) a[i] = fma(a[i], b[i], c[i]);
    return a;
}
template <int N> BH_HD vec<bool, N> isfinite(vec<float, N> v) {
    vec<bool, N> r;
    for (int i = 0; i < N; ++i) r[i] = isfinite(v[i]);
    return r;
}
template <int N> BH_HD vec<bool, N> isnan(vec<float, N> v) {
    vec<bool, N> r;
    for (int i = 0; i < N; ++i) r[i] = isnan(v[i]);
    return r;
}
template <typename T, int N> BH_HD vec<T, N> select(vec<T, N> a, vec<T, N> b, vec<bool, N> c) {
    for (int i = 0; i < N; ++i) a[i] = c[i] ? b[i] : a[i];
    return a;
}
template <int N> BH_HD float dot(vec<float, N> a, vec<float, N> b) {
    float s = 0.0f;
    for (int i = 0; i < N; ++i) s += a[i] * b[i];
    return s;
}
template <int N> BH_HD float length_squared(vec<float, N> v) { return dot(v, v); }
template <int N> BH_HD float length(vec<float, N> v) { return sqrt(dot(v, v)); }
template <int N> BH_HD float distance(vec<float, N> a, vec<float, N> b) { return length(a - b); }
template <int N> BH_HD vec<float, N> normalize(vec<float, N> v) { return v * rsqrt(dot(v, v)); }
BH_HD float3 cross(float3 a, float3 b) {
    return float3(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x);
}

// ---- matrices (only what the kernels use) ------------------------------
struct float4x4 {
    float4 c[4];
    float4x4() = default;
    BH_HD float4x4(float4 c0, float4 c1, float4 c2, float4 c3) : c{c0, c1, c2, c3} {}
};
BH_HD float determinant(const float4x4& m) {
    // Laplace expansion over 2x2 minors of the column pairs.
    const float4 a = m.c[0], b = m.c[1], cc = m.c[2], d = m.c[3];
    float s0 = a.x * b.y - a.y * b.x, s1 = a.x * b.z - a.z * b.x, s2 = a.x * b.w - a.w * b.x;
    float s3 = a.y * b.z - a.z * b.y, s4 = a.y * b.w - a.w * b.y, s5 = a.z * b.w - a.w * b.z;
    float c5 = cc.z * d.w - cc.w * d.z, c4 = cc.y * d.w - cc.w * d.y, c3 = cc.y * d.z - cc.z * d.y;
    float c2 = cc.x * d.w - cc.w * d.x, c1 = cc.x * d.z - cc.z * d.x, c0 = cc.x * d.y - cc.y * d.x;
    return s0 * c5 - s1 * c4 + s2 * c3 + s3 * c2 - s4 * c1 + s5 * c0;
}

// ---- bit casts ---------------------------------------------------------
template <typename To, typename From> BH_HD To as_type(From v) {
    static_assert(sizeof(To) == sizeof(From), "as_type size mismatch");
    To out;
    memcpy(&out, &v, sizeof(To));
    return out;
}

// ---- precise:: --------------------------------------------------------
namespace precise {
using ::bhm::acos; using ::bhm::cos; using ::bhm::sin; using ::bhm::exp;
using ::bhm::fma; using ::bhm::log; using ::bhm::pow; using ::bhm::sqrt;
using ::bhm::exp2; using ::bhm::log2; using ::bhm::atan2; using ::bhm::tanh;
}  // namespace precise

// ---- textures and samplers (inert) ------------------------------------
// The ported scenes run with the disk atlas and disk volume disabled; Metal
// binds 1x1 placeholder textures there.  These stubs return zero and report
// a 1x1 size.  The comparison against Metal output is what certifies that no
// sampled value reaches the result.
struct access { static constexpr int sample = 0, read = 1, write = 2, read_write = 3; };
enum class coord { normalized, pixel };
enum class address { clamp_to_edge, clamp_to_zero, clamp_to_border, repeat, mirrored_repeat };
enum class s_address { clamp_to_edge, clamp_to_zero, clamp_to_border, repeat, mirrored_repeat };
enum class t_address { clamp_to_edge, clamp_to_zero, clamp_to_border, repeat, mirrored_repeat };
enum class r_address { clamp_to_edge, clamp_to_zero, clamp_to_border, repeat, mirrored_repeat };
enum class filter { nearest, linear };
enum class mip_filter { none, nearest, linear };
struct sampler {
    template <typename... A> BH_HD constexpr sampler(A...) {}
};
template <typename T, int A = access::sample> struct texture2d {
    BH_HD vec<T, 4> sample(sampler, float2) const { return vec<T, 4>(T(0)); }
    BH_HD vec<T, 4> read(uint2) const { return vec<T, 4>(T(0)); }
    BH_HD uint get_width() const { return 1u; }
    BH_HD uint get_height() const { return 1u; }
};
template <typename T, int A = access::sample> struct texture3d {
    BH_HD vec<T, 4> sample(sampler, float3) const { return vec<T, 4>(T(0)); }
    BH_HD vec<T, 4> read(uint3) const { return vec<T, 4>(T(0)); }
    BH_HD uint get_width() const { return 1u; }
    BH_HD uint get_height() const { return 1u; }
    BH_HD uint get_depth() const { return 1u; }
};

// Relaxed atomics for the compose histogram kernels (Metal atomic_uint).
enum memory_order { memory_order_relaxed };
struct atomic_uint { uint v; };
BH_HD uint atomic_load_explicit(const atomic_uint* a, memory_order) {
#if defined(__CUDA_ARCH__)
    return *reinterpret_cast<const volatile uint*>(&a->v);
#else
    return __atomic_load_n(&a->v, __ATOMIC_RELAXED);
#endif
}
BH_HD uint atomic_fetch_add_explicit(atomic_uint* a, uint x, memory_order) {
#if defined(__CUDA_ARCH__)
    return atomicAdd(&a->v, x);
#else
    return __atomic_fetch_add(&a->v, x, __ATOMIC_RELAXED);
#endif
}

}  // namespace bhm
