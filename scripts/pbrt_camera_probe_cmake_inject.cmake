# This file is loaded with CMAKE_PROJECT_INCLUDE immediately after the pinned
# pbrt-v4 project() call.  The deferred function runs at the end of pbrt's own
# directory scope, where its non-GLOBAL imported dependencies and its exact
# compile/link settings are visible.  No file in the pbrt checkout is edited.

if(PROJECT_NAME STREQUAL "PBRT-V4")
  function(blackhole_add_cam0_probe)
    if(NOT DEFINED PBRT_CAMERA_PROBE_SOURCE OR
       NOT EXISTS "${PBRT_CAMERA_PROBE_SOURCE}")
      message(FATAL_ERROR
        "PBRT_CAMERA_PROBE_SOURCE must name pbrt_camera_probe.cpp")
    endif()

    add_executable(pbrt_camera_probe "${PBRT_CAMERA_PROBE_SOURCE}")
    target_compile_definitions(pbrt_camera_probe PRIVATE ${PBRT_DEFINITIONS})
    target_compile_options(pbrt_camera_probe PRIVATE ${PBRT_CXX_FLAGS})
    target_include_directories(pbrt_camera_probe PRIVATE src src/ext)
    target_link_libraries(pbrt_camera_probe PRIVATE
      ${ALL_PBRT_LIBS} pbrt_opt pbrt_warnings)
  endfunction()

  cmake_language(DEFER CALL blackhole_add_cam0_probe)
endif()
