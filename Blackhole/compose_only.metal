// Compose-only Metal translation unit. Keep the common ABI, function
// constants, disk spectra, and camera helpers identical to integral.metal,
// while deliberately excluding geodesic/volume transport implementation.
#include <metal_stdlib>
using namespace metal;

#define M_PI 3.14159265358979323846f

#include "Metal/cie_cmf.metalh"

#define BH_INCLUDE_GR_MATH 1
#include "Metal/gr_math.metal"
#undef BH_INCLUDE_GR_MATH

#define BH_INCLUDE_DISK_MODELS 1
#include "Metal/disk_models.metal"
#undef BH_INCLUDE_DISK_MODELS

#define BH_INCLUDE_SPECTRUM_VISIBLE 1
#include "Metal/spectrum_visible.metal"
#undef BH_INCLUDE_SPECTRUM_VISIBLE

// Exact compose-side decoder for the compact collision ABI. The matching
// encoder remains trace-only in volume_rt.metal; duplicating these static
// helpers avoids importing geodesic and volume transport into this unit.
static inline float3 oct_decode_unit(float2 e) {
    float3 v = float3(e.x, e.y, 1.0 - abs(e.x) - abs(e.y));
    if (v.z < 0.0) {
        float2 s = float2((v.x >= 0.0) ? 1.0 : -1.0,
                          (v.y >= 0.0) ? 1.0 : -1.0);
        v.xy = (1.0 - abs(float2(v.y, v.x))) * s;
    }
    float len2 = dot(v, v);
    return (len2 > 1e-20) ? normalize(v) : float3(0.0, 0.0, 1.0);
}

static inline CollisionInfo unpack_collision_lite32(const CollisionLite32 recLite) {
    CollisionInfo rec;
    rec.hit = (recLite.noise_dirOct_hit.w > 0.5) ? 1u : 0u;
    rec.ct = 0.0;
    rec.T = max(recLite.vDiskXYZ_T.w, 0.0);
    rec.terminalStatus = (rec.hit != 0u)
        ? RayTerminalStatusDiskHit
        : uint(clamp(round(-recLite.noise_dirOct_hit.w),
                     float(RayTerminalStatusUnset),
                     float(RayTerminalStatusAdaptiveRejectLimit)));
    rec.v_disk = float4(recLite.vDiskXYZ_T.xyz, 0.0);
    float hitEncoding = recLite.noise_dirOct_hit.w;
    float directW = (hitEncoding >= 9.5)
        ? -(1.0 + clamp(hitEncoding - 10.0, 0.0, 1.0))
        : 0.0;
    rec.direct_world = float4(oct_decode_unit(recLite.noise_dirOct_hit.yz), directW);
    rec.noise = recLite.noise_dirOct_hit.x;
    rec.emit_r_norm = 0.0;
    rec.emit_phi = 0.0;
    rec.emit_z_norm = 0.0;
    return rec;
}

// MRI atlas playback changes only the intrinsic surface source while the
// spacetime, observer, thin-surface geometry, and disk kinematics stay fixed.
// Refresh the source lanes of an already traced CollisionInfo64 buffer from
// disk coordinates exported by the trace.  This keeps the expensive ray hit,
// terminal class, g-factor, limb angle, and path diagnostics untouched.
//
// Host admission is deliberately fail-closed to realism profile 7 with the
// schema-v3 atlas contract (neutral velocity lanes).  Keeping this kernel in
// the compose-only translation unit avoids importing the geodesic graph into
// this small source-update pipeline and does not change PackedParams or
// CollisionInfo ABI.
kernel void refreshMRIAtlasSurfaceSource(
    constant Params& P [[buffer(0)]],
    device CollisionInfo* records [[buffer(1)]],
    texture2d<float, access::sample> diskAtlasTex [[texture(0)]],
    uint gid [[thread_position_in_grid]])
{
    uint count = P.width * P.height;
    if (gid >= count) return;

    CollisionInfo rec = records[gid];
    if (rec.hit == 0u || rec.terminalStatus != RayTerminalStatusDiskHit) return;

    float r = rec.emit_r_norm * max(P.rs, 1e-6);
    if (P.diskAtlasMode == 4u) {
        // Time-evolving mosaic: the emission time moves with diskFlowTime, so
        // only this factor changes between playback frames.
        rec.noise = 0.0;
        rec.T = disk_thin_surface_teff(r, P)
              * disk_mri_mosaic_time_teff_factor(rec.emit_r_norm, rec.emit_phi, rec.ct, P, diskAtlasTex);
        records[gid] = rec;
        return;
    }
    float2 atlasSource = disk_mri_atlas_surface_source(
        r,
        rec.emit_phi,
        P,
        diskAtlasTex
    );
    rec.noise = atlasSource.y;
    rec.T = disk_thin_surface_teff(r, P) * atlasSource.x;
    records[gid] = rec;
}

#define BH_COMPOSE_ONLY 1
#define BH_INCLUDE_POST_COMPOSE 1
#include "Metal/post_compose.metal"
#undef BH_INCLUDE_POST_COMPOSE
#undef BH_COMPOSE_ONLY
