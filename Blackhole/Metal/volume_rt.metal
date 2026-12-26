// Auto-split from integral.metal (Phase 2 refactor).
#if defined(BH_INCLUDE_VOLUME_RT) && (BH_INCLUDE_VOLUME_RT)
#ifndef BH_KERR_CAPTURE_EXCISION_EPS_MULTIPLE
#define BH_KERR_CAPTURE_EXCISION_EPS_MULTIPLE 32.0
#endif

#include "Trace/Transport/volume_accumulator.metalh"

#include "Trace/Transport/covariant_local_state.metalh"

#include "Trace/Transport/native_grmhd_sampling.metalh"

#include "Trace/Transport/covariant_scalar_transfer.metalh"

#define BH_INCLUDE_VOLUME_TRANSPORT_LEGACY 1
#include "VolumeTransport/legacy.metal"
#undef BH_INCLUDE_VOLUME_TRANSPORT_LEGACY

#define BH_INCLUDE_VOLUME_TRANSPORT_GRMHD 1
#include "VolumeTransport/grmhd.metal"
#undef BH_INCLUDE_VOLUME_TRANSPORT_GRMHD

#include "Trace/Dispatch/forward_declarations.metalh"

#include "Trace/Geodesics/surface_event_geometry.metalh"

#include "Trace/Geodesics/thin_surface_refinement.metalh"

#include "Trace/Geodesics/thick_surface_refinement.metalh"

#include "Trace/Geodesics/surface_hit_commit.metalh"

#include "Trace/Geodesics/adaptive_step.metalh"

#include "Trace/Geodesics/escape_and_terminal.metalh"

#include "Trace/Geodesics/kerr_invariants_capture.metalh"

#include "Trace/Geodesics/schwarzschild.metalh"

#include "Trace/Geodesics/kerr_bl_surface_dispatch.metalh"

#include "Trace/Transport/covariant_config.metalh"

#include "Trace/Transport/covariant_dense_state.metalh"

#include "Trace/Transport/covariant_volume_segment.metalh"

#include "Trace/Geodesics/kerr_bl_volume.metalh"

#include "Trace/Transport/volume_segment.metalh"

#include "Trace/Dispatch/collision_init.metalh"

#include "Trace/KerrSchild/ks_observer_launch.metalh"

#include "Trace/KerrSchild/ks_certified_events.metalh"

#include "Trace/KerrSchild/ks_vacuum_candidate.metalh"

#include "Trace/KerrSchild/ks_surface_geometry.metalh"

#include "Trace/KerrSchild/ks_slab_events.metalh"

#include "Trace/KerrSchild/ks_medium_sample.metalh"

#include "Trace/KerrSchild/ks_fractional_state.metalh"

#include "Trace/KerrSchild/ks_volume_transfer.metalh"
#include "Trace/KerrSchild/ks_box_light.metalh"

#include "Trace/KerrSchild/ks_radiation_table.metalh"

#include "Trace/KerrSchild/ks_volume_march.metalh"

#include "Trace/KerrSchild/ks_disk_event.metalh"

#include "Trace/KerrSchild/ks_path_cache.metalh"
#include "Trace/KerrSchild/ks_primary_ray.metalh"

#include "Trace/Dispatch/observer_diagnostic.metalh"


#include "Trace/Geodesics/procedural_surface_source.metalh"

#include "Trace/Transport/grmhd_debug_policy.metalh"

#define BH_INCLUDE_VOLUME_TRANSPORT_COMMIT 1
#include "VolumeTransport/commit.metal"
#undef BH_INCLUDE_VOLUME_TRANSPORT_COMMIT

#include "Trace/Transport/volume_hit_commit.metalh"

#include "Trace/Dispatch/single_ray.metalh"

#define BH_INCLUDE_VISIBLE_TRANSPORT_BRIDGE 1
#include "Visible/bridge.metal"
#undef BH_INCLUDE_VISIBLE_TRANSPORT_BRIDGE

#define BH_INCLUDE_VOLUME_RT_BUNDLE 1
#include "Bundle/ray_bundle.metal"
#undef BH_INCLUDE_VOLUME_RT_BUNDLE

#include "Trace/Dispatch/terminal_ledger.metalh"

#include "Trace/Dispatch/classic_core.metalh"

#include "Trace/Dispatch/bundle_core.metalh"

#include "Trace/Dispatch/render_kernels.metalh"

#include "Validation/ks_trajectory.metalh"

#include "Validation/ks_certified_events.metalh"

#include "Validation/ks_primitives.metalh"

#include "Validation/kerr_reference.metalh"

#include "Trace/Transport/grmhd_units_readback.metalh"

#include "Validation/covariant_transfer.metalh"

#include "Validation/covariant_dense_output.metalh"

#include "Validation/native_grmhd_runtime.metalh"

#include "Validation/ks_coordinate_bridge.metalh"

#include "Validation/ks_native_rt.metalh"

#include "Validation/ks_observer_launch.metalh"

#include "Validation/ks_slab_events.metalh"

#include "Validation/ks_volume_sample.metalh"

#endif

#include "Validation/ks_slab_transfer.metalh"
