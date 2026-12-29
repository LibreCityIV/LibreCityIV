if(NOT APPLE OR NOT CMAKE_SYSTEM_PROCESSOR STREQUAL "arm64")
    message(FATAL_ERROR "Mac Visual requires an Apple Silicon host")
endif()
include("${CMAKE_CURRENT_LIST_DIR}/Runtime.cmake")
set(GTA4_DEPS_MAC_DIR "${CMAKE_CURRENT_SOURCE_DIR}/build/deps_mac" CACHE PATH "Native dependencies")
set(GTA4_BREW_PREFIX "/opt/homebrew" CACHE PATH "Homebrew prefix")
set(GTA4_LIFTED_ARCHIVE "" CACHE FILEPATH "Mach-O CE archive with the IV hooks")
if(NOT GTA4_LIFTED_ARCHIVE)
    message(FATAL_ERROR "Provide GTA4_LIFTED_ARCHIVE, the visual target cannot run with stubs")
endif()
gta4_runtime_sources(visual_src TRUE)
add_library(visual_runtime STATIC ${visual_src}
    runtime/composition/session.cpp runtime/composition/guest_entry.c runtime/composition/guest_runtime.cpp
    runtime/weather/iv_weather.c runtime/weather/ripple_contacts.c runtime/weather/ce_ripple_edge.c runtime/weather/iv_ripples.c
    runtime/motion/ce_getup.c runtime/motion/ce_pose.c runtime/motion/ce_sweep.c runtime/motion/ce_phases.c runtime/motion/iv_getup.c)
option(GTA4_IV_DODGE "CE player dodge window from first pressed sample" OFF)
option(GTA4_MAC_DUEL_PROBE "Observe melee choices during the Mac-only sparring take" OFF)
option(GTA4_IV_PAIRED_FALL "Use the CE player counter KO transition" OFF)
if(GTA4_MAC_DUEL_PROBE OR GTA4_IV_PAIRED_FALL)
    target_sources(visual_runtime PRIVATE runtime/motion/ce_fall.c)
endif()
if(GTA4_MAC_DUEL_PROBE)
    target_compile_definitions(visual_runtime PUBLIC GTA4_MAC_DUEL_PROBE=1)
endif()
if(GTA4_IV_DODGE)
    target_sources(visual_runtime PRIVATE runtime/motion/ce_dodge.c)
endif()
target_compile_definitions(visual_runtime PUBLIC GTA4_FOLD8_CE=1 GTA4_PASS953=1 GTA4_MAC_VISUAL=1
    GTA4_IV_WEATHER=1 GTA4_IV_GETUP=1 GTA4_ENABLE_SDL2=1 GTA4_ENABLE_DXVK_NATIVE=1
    GTA4_ENABLE_OPENAL=1 GTA4_ENABLE_FFMPEG=1)
target_compile_options(visual_runtime PRIVATE -D_DARWIN_C_SOURCE -O2 -mcpu=native -fno-math-errno)
foreach(dir core composition win32 vcomp native_overrides rage_fixes d3d9_bridge d3d9_bridge/sal_compat audio video input weather motion)
    target_include_directories(visual_runtime PUBLIC "${GTA4_RUNTIME_DIR}/${dir}")
endforeach()
set(deps "${GTA4_DEPS_MAC_DIR}")
target_include_directories(visual_runtime PUBLIC "${deps}/dxvk/include/dxvk" "${deps}/DirectXMath/Inc"
    "${deps}/openal/include" "${deps}/zlib-ng/include" "${GTA4_BREW_PREFIX}/include"
    "${GTA4_BREW_PREFIX}/include/SDL2")
enable_language(OBJCXX)
add_executable(mac_visual host_pc/visual/main.cpp host_pc/visual/capture.cpp host_pc/visual/panel.mm)
set_source_files_properties(host_pc/visual/panel.mm PROPERTIES COMPILE_OPTIONS "-fobjc-arc")
target_link_directories(mac_visual PRIVATE "${GTA4_BREW_PREFIX}/lib")
target_link_libraries(mac_visual PRIVATE visual_runtime "${GTA4_LIFTED_ARCHIVE}"
    "${deps}/dxvk/lib/libdxvk_d3d9.dylib" "${deps}/openal/lib/libopenal.a" "${deps}/zlib-ng/lib/libz.a"
    SDL2 avformat avcodec swresample swscale avutil "-framework Foundation" "-framework QuartzCore" "-framework AppKit")
target_link_options(mac_visual PRIVATE "-Wl,-u,_gta4_wire_subsystem_hooks")
set_target_properties(mac_visual PROPERTIES BUILD_RPATH "${deps}/dxvk/lib")
