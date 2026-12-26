# Source inventory shared by the Android and host runtime archives. Keep the
# platform entry point, library imports and compiler flags in their targets.
get_filename_component(GTA4_RUNTIME_DIR "${CMAKE_CURRENT_LIST_DIR}/../runtime" ABSOLUTE)

set(GTA4_RUNTIME_CORE_SOURCES
    "${GTA4_RUNTIME_DIR}/core/mem.c"
    "${GTA4_RUNTIME_DIR}/core/dispatch.c"
    "${GTA4_RUNTIME_DIR}/core/pe_loader.c"
    "${GTA4_RUNTIME_DIR}/core/tls_seh.c"
)
set(GTA4_RUNTIME_NATIVE_SOURCES
    "${GTA4_RUNTIME_DIR}/vcomp/sched_rp6.c"
    "${GTA4_RUNTIME_DIR}/native_overrides/zlib_ng_bridge.c"
    "${GTA4_RUNTIME_DIR}/native_overrides/crt_overrides.c"
    "${GTA4_RUNTIME_DIR}/native_overrides/rage_hash_math.cpp"
    "${GTA4_RUNTIME_DIR}/native_overrides/rage_hotspots_neon.cpp"
)
set(GTA4_RUNTIME_FONT "${GTA4_RUNTIME_DIR}/native_overrides/rage_font.cpp")

# The isolated NDK link probe calls only the native override registrar.
set(GTA4_RUNTIME_PROBE_SOURCES
    ${GTA4_RUNTIME_CORE_SOURCES}
    ${GTA4_RUNTIME_NATIVE_SOURCES}
    "${GTA4_RUNTIME_FONT}"
)

function(gta4_runtime_sources output ce dxvk)
    set(sources
        ${GTA4_RUNTIME_CORE_SOURCES}
        ${GTA4_RUNTIME_NATIVE_SOURCES}
        "${GTA4_RUNTIME_DIR}/composition/registry.c"
        "${GTA4_RUNTIME_DIR}/composition/wiring.c"
        "${GTA4_RUNTIME_DIR}/composition/training.c"
        "${GTA4_RUNTIME_DIR}/rage_fixes/rage_fixes.cpp"
        "${GTA4_RUNTIME_DIR}/d3d9_bridge/d3d9_shim.c"
        "${GTA4_RUNTIME_DIR}/d3d9_bridge/d3d9_ctab.c"
        "${GTA4_RUNTIME_DIR}/d3d9_bridge/d3dx9_math.cpp"
        "${GTA4_RUNTIME_DIR}/d3d9_bridge/d3dx9_c_bridge.cpp"
        "${GTA4_RUNTIME_DIR}/d3d9_bridge/rp6_glyphs.c"
        "${GTA4_RUNTIME_DIR}/win32/kernel32_shim.c"
        "${GTA4_RUNTIME_DIR}/win32/user32_gdi32_shim.c"
        "${GTA4_RUNTIME_DIR}/win32/misc_win32_shim.c"
        "${GTA4_RUNTIME_DIR}/win32/crypt_wintrust_ws2_shim.c"
        "${GTA4_RUNTIME_DIR}/win32/offline_trilogy_shim.c"
        "${GTA4_RUNTIME_DIR}/audio/dsound_openal_shim.c"
        "${GTA4_RUNTIME_DIR}/audio/winmm_audio_shim.c"
        "${GTA4_RUNTIME_DIR}/audio/wmvcore_ffmpeg_shim.c"
        "${GTA4_RUNTIME_DIR}/video/binkw32_ffmpeg_shim.c"
        "${GTA4_RUNTIME_DIR}/input/sdl_rp6_input.c"
        "${GTA4_RUNTIME_DIR}/input/dinput8_xinput_shim.c"
    )
    # Fold8 uses CE files directly and the lifted CFont implementations.
    if(NOT ce)
        list(APPEND sources "${GTA4_RUNTIME_FONT}" "${GTA4_RUNTIME_DIR}/rage_fixes/vfs_hud_scaler.cpp")
    endif()
    if(dxvk)
        list(APPEND sources "${GTA4_RUNTIME_DIR}/d3d9_bridge/dxvk_backend.cpp")
    endif()
    set(${output} ${sources} PARENT_SCOPE)
endfunction()
