cmake_minimum_required(VERSION 3.22.1)
project(gta4recomp_android LANGUAGES C CXX)

set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Target guard: Fold8 CE is strictly arm64-v8a
if(ANDROID AND NOT "${ANDROID_ABI}" STREQUAL "arm64-v8a")
    message(FATAL_ERROR "LibreCity IV Android only supports arm64-v8a (got: ${ANDROID_ABI})")
endif()

# Repository root relative to android/app/src/main/cpp
get_filename_component(GTA4_REPO_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../../../.." ABSOLUTE)
set(GTA4_RUNTIME_DIR       "${GTA4_REPO_ROOT}/runtime")
set(GTA4_ANDROID_BUILD_DIR "${GTA4_REPO_ROOT}/build/android_arm64")
set(GTA4_DEPS_DIR          "${GTA4_ANDROID_BUILD_DIR}/deps")

set(GTA4_LIFTED_ARCHIVE "${GTA4_ANDROID_BUILD_DIR}/libgta4_lifted_arm64.a"
    CACHE FILEPATH "Prebuilt ARM64 machine code or ThinLTO archive of lifted functions")
set(GTA4_GAME_PGO "OFF" CACHE STRING "Training mode of the prebuilt game archive: OFF, GEN, USE")
set(GTA4_GAME_PGO_ID "" CACHE STRING "Fold8 training input digest")
set(GTA4_GAME_PROFDATA "" CACHE FILEPATH "Exact profile used by the game archive")
set(GTA4_DXVK_DIR        "${GTA4_DEPS_DIR}/dxvk"
    CACHE PATH "Prebuilt Android ARM64 dxvk-native prefix")
set(GTA4_SDL2_DIR        "${GTA4_DEPS_DIR}/sdl2"
    CACHE PATH "Prebuilt Android ARM64 SDL2 prefix")
set(GTA4_OPENAL_DIR      "${GTA4_DEPS_DIR}/openal-soft"
    CACHE PATH "Prebuilt Android ARM64 OpenAL Soft prefix")
set(GTA4_FFMPEG_DIR      "${GTA4_DEPS_DIR}/ffmpeg"
    CACHE PATH "Prebuilt Android ARM64 FFmpeg prefix")
set(GTA4_ZLIB_NG_DIR     "${GTA4_DEPS_DIR}/zlib-ng"
    CACHE PATH "Prebuilt Android ARM64 zlib-ng prefix")
set(GTA4_DIRECTXMATH_DIR "${GTA4_DEPS_DIR}/DirectXMath"
    CACHE PATH "Prebuilt DirectXMath headers")
set(GTA4_ADRENOTOOLS_DIR "${GTA4_DEPS_DIR}/libadrenotools"
    CACHE PATH "Prebuilt libadrenotools source tree")

option(GTA4_ENABLE_DXVK_NATIVE  "Link Android ARM64 dxvk-native D3D9-over-Vulkan backend" ON)
option(GTA4_ENABLE_OPENAL       "Link Android ARM64 OpenAL Soft (AAudio/Oboe + EAX)" ON)
option(GTA4_ENABLE_SDL2         "Link Android ARM64 SDL2 (Gamepad/WSI)" ON)
option(GTA4_ENABLE_FFMPEG       "Link Android ARM64 static FFmpeg (Bink + WMVCore)" ON)
option(GTA4_ENABLE_ZLIB_NG      "Link Android ARM64 static zlib-ng (NEON + ARMv8 CRC32)" ON)
option(GTA4_LINK_LIFTED_ARCHIVE "Link prebuilt build/android_arm64/libgta4_lifted_arm64.a" ON)
option(GTA4_LINK_RUNTIME        "Compile and link LibreCity IV runtime C/C++ shims" ON)
option(GTA4_ENABLE_THINLTO      "Enable Clang ThinLTO + lld matching libgta4_lifted_arm64.a" ON)
# Only the isolated core link check configures without graphics and the Turnip loader.
set(GTA4_FOLD8_CE ON)
if(GTA4_CORE_PROBE)
    set(GTA4_FOLD8_CE OFF)
endif()
option(GTA4_CE_NAV_WAKE        "Observe CE navigation delays in a separate Lab package" OFF)
option(GTA4_IV_ENTITY_LINKS     "Serialize CE link eviction in full game archives" OFF)
option(GTA4_IV_WEATHER          "Enable the CE weather hooks in a full game build" ${GTA4_FOLD8_CE})
option(GTA4_IV_GETUP            "Observe the stock CE get-up selection in pass 953" OFF)
option(GTA4_IV_DODGE            "CE player dodge window from first pressed sample" OFF)
if(GTA4_IV_DODGE AND NOT (GTA4_FOLD8_CE AND GTA4_LINK_LIFTED_ARCHIVE))
    message(FATAL_ERROR "IV dodge requires the CE game archive")
endif()
option(GTA4_PASS953             "Diagnostic IV overpass camera and car playback" OFF)
if(GTA4_PASS953 AND NOT (GTA4_FOLD8_CE AND GTA4_IV_WEATHER AND GTA4_ENABLE_DXVK_NATIVE AND GTA4_LINK_LIFTED_ARCHIVE))
    message(FATAL_ERROR "Pass953 requires CE, IV weather, FoldInputs and a game archive")
endif()

if(GTA4_FOLD8_CE)
    # Avoid embedding the clone, dependency prefix and private build directory
    # in __FILE__, debug paths and the ELF build ID.
    add_compile_options("-ffile-prefix-map=${GTA4_REPO_ROOT}=."
                        "-ffile-prefix-map=${CMAKE_CURRENT_BINARY_DIR}=./build"
                        "-fdebug-compilation-dir=.")
    if(ANDROID_NDK)
        add_compile_options("-ffile-prefix-map=${ANDROID_NDK}=./ndk")
    endif()
    foreach(_dep DXVK SDL2 OPENAL FFMPEG ZLIB_NG DIRECTXMATH ADRENOTOOLS)
        add_compile_options("-ffile-prefix-map=${GTA4_${_dep}_DIR}=./deps/${_dep}")
    endforeach()
endif()

set(GTA4_ARM64_ISA_FLAGS "-march=armv8.5-a+crypto+fp16+dotprod+rcpc+i8mm+bf16 -mtune=cortex-x3"
    CACHE STRING "ARM64 ISA/tuning flags matching Snapdragon 8 Gen 2 (no SVE) and libgta4_lifted_arm64.a")
separate_arguments(GTA4_ARM64_ISA_FLAGS_LIST NATIVE_COMMAND "${GTA4_ARM64_ISA_FLAGS}")

set(GTA4_LTO_FLAGS "")
if(GTA4_ENABLE_THINLTO)
    set(GTA4_LTO_FLAGS "-flto=thin")
endif()

message(STATUS "=== LibreCity IV Android ARM64 Backend Configuration ===")
message(STATUS "  GTA4_LINK_RUNTIME        = ${GTA4_LINK_RUNTIME}")
message(STATUS "  GTA4_LINK_LIFTED_ARCHIVE = ${GTA4_LINK_LIFTED_ARCHIVE}")
message(STATUS "  GTA4_ENABLE_DXVK_NATIVE  = ${GTA4_ENABLE_DXVK_NATIVE} (${GTA4_DXVK_DIR})")
message(STATUS "  GTA4_ENABLE_OPENAL       = ${GTA4_ENABLE_OPENAL} (${GTA4_OPENAL_DIR})")
message(STATUS "  GTA4_ENABLE_SDL2         = ${GTA4_ENABLE_SDL2} (${GTA4_SDL2_DIR})")
message(STATUS "  GTA4_ENABLE_FFMPEG       = ${GTA4_ENABLE_FFMPEG} (${GTA4_FFMPEG_DIR})")
message(STATUS "  GTA4_ENABLE_ZLIB_NG      = ${GTA4_ENABLE_ZLIB_NG} (${GTA4_ZLIB_NG_DIR})")
message(STATUS "  GTA4_ENABLE_THINLTO      = ${GTA4_ENABLE_THINLTO}")

# ---------------------------------------------------------------------------
# 1. Prebuilt Android ARM64 Backends
# ---------------------------------------------------------------------------
set(GTA4_BUNDLED_SHARED_LIBS "")

if(GTA4_ENABLE_SDL2)
    if(NOT EXISTS "${GTA4_SDL2_DIR}/lib/libSDL2.so")
        message(FATAL_ERROR "ARM64 libSDL2.so not found in ${GTA4_SDL2_DIR}/lib")
    endif()
    add_library(gta4_sdl2_arm64 SHARED IMPORTED GLOBAL)
    set_target_properties(gta4_sdl2_arm64 PROPERTIES
        IMPORTED_LOCATION "${GTA4_SDL2_DIR}/lib/libSDL2.so"
        IMPORTED_NO_SONAME FALSE
        INTERFACE_INCLUDE_DIRECTORIES "${GTA4_SDL2_DIR}/include;${GTA4_SDL2_DIR}/include/SDL2"
    )
    list(APPEND GTA4_BUNDLED_SHARED_LIBS "${GTA4_SDL2_DIR}/lib/libSDL2.so")
endif()

if(GTA4_ENABLE_DXVK_NATIVE)
    if(NOT EXISTS "${GTA4_DXVK_DIR}/lib/libdxvk_d3d9.so")
        message(FATAL_ERROR "ARM64 libdxvk_d3d9.so not found in ${GTA4_DXVK_DIR}/lib")
    endif()
    add_library(gta4_dxvk_d3d9_arm64 SHARED IMPORTED GLOBAL)
    set_target_properties(gta4_dxvk_d3d9_arm64 PROPERTIES
        IMPORTED_LOCATION "${GTA4_DXVK_DIR}/lib/libdxvk_d3d9.so"
        IMPORTED_NO_SONAME FALSE
        INTERFACE_INCLUDE_DIRECTORIES "${GTA4_DXVK_DIR}/include/dxvk"
    )
    list(APPEND GTA4_BUNDLED_SHARED_LIBS "${GTA4_DXVK_DIR}/lib/libdxvk_d3d9.so")
endif()

if(GTA4_ENABLE_OPENAL)
    if(NOT EXISTS "${GTA4_OPENAL_DIR}/lib/libopenal.so")
        message(FATAL_ERROR "ARM64 libopenal.so not found in ${GTA4_OPENAL_DIR}/lib")
    endif()
    add_library(gta4_openal_arm64 SHARED IMPORTED GLOBAL)
    set_target_properties(gta4_openal_arm64 PROPERTIES
        IMPORTED_LOCATION "${GTA4_OPENAL_DIR}/lib/libopenal.so"
        IMPORTED_NO_SONAME FALSE
        INTERFACE_INCLUDE_DIRECTORIES "${GTA4_OPENAL_DIR}/include"
    )
    list(APPEND GTA4_BUNDLED_SHARED_LIBS "${GTA4_OPENAL_DIR}/lib/libopenal.so")
endif()

set(GTA4_FFMPEG_LIBS "")
if(GTA4_ENABLE_FFMPEG)
    if(NOT EXISTS "${GTA4_FFMPEG_DIR}/lib/libavcodec.a")
        message(FATAL_ERROR "ARM64 FFmpeg not found in ${GTA4_FFMPEG_DIR}/lib")
    endif()
    set(GTA4_FFMPEG_LIBS
        "${GTA4_FFMPEG_DIR}/lib/libavformat.a"
        "${GTA4_FFMPEG_DIR}/lib/libavcodec.a"
        "${GTA4_FFMPEG_DIR}/lib/libswresample.a"
        "${GTA4_FFMPEG_DIR}/lib/libswscale.a"
        "${GTA4_FFMPEG_DIR}/lib/libavutil.a"
    )
endif()

set(GTA4_ZLIB_NG_LIB "")
if(GTA4_ENABLE_ZLIB_NG)
    if(NOT EXISTS "${GTA4_ZLIB_NG_DIR}/lib/libz.a")
        message(FATAL_ERROR "ARM64 zlib-ng libz.a not found in ${GTA4_ZLIB_NG_DIR}/lib")
    endif()
    set(GTA4_ZLIB_NG_LIB "${GTA4_ZLIB_NG_DIR}/lib/libz.a")
endif()

# ---------------------------------------------------------------------------
# 2. bylaws/libadrenotools (rootless Mesa Turnip loader + 4 hooks)
# ---------------------------------------------------------------------------
if(ANDROID AND EXISTS "${GTA4_ADRENOTOOLS_DIR}/CMakeLists.txt")
    if(NOT DEFINED CMAKE_ANDROID_ARCH_ABI)
        set(CMAKE_ANDROID_ARCH_ABI "${ANDROID_ABI}")
    endif()
    set(adreno_src "${GTA4_ADRENOTOOLS_DIR}")
    if(GTA4_FOLD8_CE)
        find_package(Python3 COMPONENTS Interpreter REQUIRED)
        set(adreno_tools "${GTA4_REPO_ROOT}/tools/android")
        set(adreno_src "${CMAKE_CURRENT_BINARY_DIR}/fold8-adrenotools-src")
        execute_process(
            COMMAND "${Python3_EXECUTABLE}" -B "${adreno_tools}/stage_adrenotools.py"
                    "${GTA4_ADRENOTOOLS_DIR}" "${adreno_src}"
            OUTPUT_VARIABLE adreno_inputs OUTPUT_STRIP_TRAILING_WHITESPACE
            COMMAND_ERROR_IS_FATAL ANY)
        set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
            "${adreno_tools}/stage_adrenotools.py" "${adreno_tools}/fold8-adrenotools.patch"
            ${adreno_inputs})
    endif()
    add_subdirectory("${adreno_src}" "${CMAKE_CURRENT_BINARY_DIR}/libadrenotools")
    if(GTA4_FOLD8_CE)
        foreach(target adrenotools hook_impl linkernsbypass)
            target_compile_options(${target} PRIVATE
                -Werror=missing-designated-field-initializers -Werror=format-truncation)
        endforeach()
    endif()
    set(GTA4_HAS_ADRENOTOOLS ON)
elseif(GTA4_FOLD8_CE)
    message(FATAL_ERROR "Fold8 requires libadrenotools for Mesa Turnip")
else()
    message(WARNING "libadrenotools not found at ${GTA4_ADRENOTOOLS_DIR}; building without Turnip loader")
    set(GTA4_HAS_ADRENOTOOLS OFF)
endif()

# ---------------------------------------------------------------------------
# 3. LibreCity IV runtime library (all runtime/* modules)
# ---------------------------------------------------------------------------
if(GTA4_LINK_RUNTIME)
    include("${GTA4_REPO_ROOT}/cmake/Runtime.cmake")
    gta4_runtime_sources(GTA4_RUNTIME_SOURCES "${GTA4_ENABLE_DXVK_NATIVE}")
    add_library(gta4_runtime STATIC ${GTA4_RUNTIME_SOURCES})
    target_compile_definitions(gta4_runtime PRIVATE GTA4_FOLD8_CE=1)
    if(GTA4_CE_NAV_WAKE AND GTA4_FOLD8_CE)
        target_compile_definitions(gta4_runtime PRIVATE GTA4_CE_NAV_WAKE=1)
    endif()

    if(GTA4_ENABLE_ZLIB_NG)
        target_include_directories(gta4_runtime BEFORE PUBLIC "${GTA4_ZLIB_NG_DIR}/include")
        target_link_libraries(gta4_runtime PUBLIC "${GTA4_ZLIB_NG_LIB}")
    endif()

    target_include_directories(gta4_runtime PUBLIC
        "${GTA4_RUNTIME_DIR}/core"
        "${GTA4_RUNTIME_DIR}/composition"
        "${GTA4_RUNTIME_DIR}/vcomp"
        "${GTA4_RUNTIME_DIR}/native_overrides"
        "${GTA4_RUNTIME_DIR}/rage_fixes"
        "${GTA4_RUNTIME_DIR}/d3d9_bridge"
        "${GTA4_RUNTIME_DIR}/d3d9_bridge/sal_compat"
        "${GTA4_DIRECTXMATH_DIR}/Inc"
        "${GTA4_RUNTIME_DIR}/win32"
        "${GTA4_RUNTIME_DIR}/audio"
        "${GTA4_RUNTIME_DIR}/video"
        "${GTA4_RUNTIME_DIR}/input"
    )

    target_compile_options(gta4_runtime PRIVATE
        -O3
        -fomit-frame-pointer
        -fno-math-errno
        -fno-trapping-math
        -fstrict-aliasing
        -fPIC
        -fvisibility=hidden
        -ffunction-sections
        -fdata-sections
        ${GTA4_ARM64_ISA_FLAGS_LIST}
        ${GTA4_LTO_FLAGS}
        -Wno-unused-parameter
        -Wno-unused-function
    )
    target_link_libraries(gta4_runtime PUBLIC log m z)

    if(GTA4_ENABLE_SDL2)
        target_compile_definitions(gta4_runtime PUBLIC GTA4_ENABLE_SDL2=1 DW8_ENABLE_SDL2=1)
        target_link_libraries(gta4_runtime PUBLIC gta4_sdl2_arm64)
    endif()
    if(GTA4_ENABLE_OPENAL)
        target_compile_definitions(gta4_runtime PUBLIC GTA4_ENABLE_OPENAL=1)
        target_link_libraries(gta4_runtime PUBLIC gta4_openal_arm64)
    endif()
    if(GTA4_ENABLE_DXVK_NATIVE)
        target_compile_definitions(gta4_runtime PUBLIC GTA4_ENABLE_DXVK_NATIVE=1 DW8_ENABLE_DXVK_NATIVE=1)
        target_link_libraries(gta4_runtime PUBLIC gta4_dxvk_d3d9_arm64)
    endif()
    if(GTA4_ENABLE_FFMPEG)
        target_compile_definitions(gta4_runtime PUBLIC GTA4_ENABLE_FFMPEG=1)
        target_include_directories(gta4_runtime PUBLIC "${GTA4_FFMPEG_DIR}/include")
        target_link_libraries(gta4_runtime PUBLIC ${GTA4_FFMPEG_LIBS})
    endif()
endif()

# ---------------------------------------------------------------------------
# 4. Main JNI shared library: libgta4recomp.so
# ---------------------------------------------------------------------------
add_library(gta4recomp SHARED
    adreno_driver.h
    adreno_driver.cpp
    jni_bridge.cpp
    "${GTA4_RUNTIME_DIR}/composition/session.cpp"
)
target_include_directories(gta4recomp PRIVATE
    "${GTA4_RUNTIME_DIR}/composition"
    "${GTA4_RUNTIME_DIR}/host")
if(GTA4_LINK_RUNTIME)
    target_sources(gta4recomp PRIVATE
        "${GTA4_RUNTIME_DIR}/composition/guest_entry.c"
        "${GTA4_RUNTIME_DIR}/composition/guest_runtime.cpp")
endif()

if(GTA4_FOLD8_CE)
    if(NOT GTA4_ENABLE_DXVK_NATIVE)
        message(FATAL_ERROR "Fold8 requires DXVK Native with Mesa Turnip")
    endif()
    if(NOT GTA4_LINK_RUNTIME)
        message(FATAL_ERROR "GTA4_FOLD8_CE requires GTA4_LINK_RUNTIME")
    endif()
    if(GTA4_ENABLE_THINLTO)
        # Relative input names stabilize ThinLTO's promoted symbol suffixes
        # and the linked ELF build ID across different checkout directories.
        # Ninja runs the compiler from the top-level build directory.
        file(CREATE_LINK "${GTA4_RUNTIME_DIR}" "${CMAKE_BINARY_DIR}/fold8-runtime" SYMBOLIC)
        file(CREATE_LINK "${CMAKE_CURRENT_SOURCE_DIR}" "${CMAKE_BINARY_DIR}/fold8-jni" SYMBOLIC)
        set(_relative_source "${CMAKE_CURRENT_SOURCE_DIR}/relative_source.sh")
        foreach(_lang C CXX)
            set_property(TARGET gta4_runtime gta4recomp PROPERTY ${_lang}_COMPILER_LAUNCHER
                bash "${_relative_source}" "${GTA4_RUNTIME_DIR}" "${CMAKE_CURRENT_SOURCE_DIR}"
                ${CMAKE_${_lang}_COMPILER_LAUNCHER})
        endforeach()
    endif()
    if(GTA4_PASS953)
        target_compile_definitions(gta4_runtime PRIVATE GTA4_PASS953=1)
        target_compile_definitions(gta4recomp PRIVATE GTA4_PASS953=1)
    endif()
    file(SHA256 "${GTA4_DXVK_DIR}/lib/libdxvk_d3d9.so" FOLD_DXVK_SHA)
    target_compile_definitions(gta4recomp PRIVATE GTA4_FOLD8_CE=1
        FOLD_DXVK_SHA="${FOLD_DXVK_SHA}")
    # Only the game archive is instrumented. Ensure the final DSO links the
    # matching LLVM runtime, and let the guest lifecycle own profile writes.
    if(GTA4_GAME_PGO STREQUAL "GEN")
        string(LENGTH "${GTA4_GAME_PGO_ID}" _id_len)
        if(NOT _id_len EQUAL 64 OR NOT GTA4_GAME_PGO_ID MATCHES "^[0-9a-f]+$")
            message(FATAL_ERROR "Invalid Fold8 game training ID")
        endif()
        target_compile_definitions(gta4_runtime PUBLIC GTA4_FOLD8_PGO_ID="${GTA4_GAME_PGO_ID}")
        target_link_options(gta4recomp PRIVATE -fprofile-generate)
    elseif(GTA4_GAME_PGO STREQUAL "USE")
        if(NOT EXISTS "${GTA4_GAME_PROFDATA}")
            message(FATAL_ERROR "Missing profile used by the Fold8 archive")
        endif()
        file(SHA256 "${GTA4_GAME_PROFDATA}" _game_profile_sha)
        target_link_options(gta4recomp PRIVATE "-fprofile-use=${GTA4_GAME_PROFDATA}")
        set_property(TARGET gta4recomp APPEND PROPERTY LINK_DEPENDS "${GTA4_GAME_PROFDATA}")
    elseif(NOT GTA4_GAME_PGO STREQUAL "OFF")
        message(FATAL_ERROR "Invalid GTA4_GAME_PGO mode")
    endif()
    # The APK builder always configures before running Ninja. An archive, a
    # ThinLTO profile or a backend can be replaced with its old mtime intact.
    set(_game_archive_sha "")
    if(GTA4_LINK_LIFTED_ARCHIVE AND EXISTS "${GTA4_LIFTED_ARCHIVE}")
        if(GTA4_IV_ENTITY_LINKS)
            # Protect CE pool insertion and removal together, including reentry
            # through cleanup. Both calls must use the same recursive section.
            target_sources(gta4recomp PRIVATE "${GTA4_RUNTIME_DIR}/native_overrides/ce_entity_links.c")
            target_link_options(gta4recomp PRIVATE
                "-Wl,--wrap=L_01484710" "-Wl,--wrap=L_01484820")
        endif()
        if(GTA4_IV_WEATHER)
            # Keep CE-specific call sites outside the translator and its
            # archives. Each wrapper executes the original routine.
            target_sources(gta4recomp PRIVATE
                "${GTA4_RUNTIME_DIR}/weather/iv_weather.c"
                "${GTA4_RUNTIME_DIR}/weather/ripple_contacts.c"
                "${GTA4_RUNTIME_DIR}/weather/ce_ripple_edge.c"
                "${GTA4_RUNTIME_DIR}/weather/iv_ripples.c")
            target_include_directories(gta4recomp PRIVATE "${GTA4_RUNTIME_DIR}/weather")
            target_compile_definitions(gta4recomp PRIVATE GTA4_IV_WEATHER=1)
            target_link_options(gta4recomp PRIVATE
                "-Wl,--wrap=L_015B5D20"
                "-Wl,--wrap=L_015DDBC0" "-Wl,--wrap=L_0144F670")
            if(GTA4_PASS953)
                target_link_options(gta4recomp PRIVATE
                    "-Wl,--wrap=L_0147FBF0" "-Wl,--wrap=L_01456AB0"
                    "-Wl,--wrap=L_012EE720" "-Wl,--wrap=L_012F0310")
            endif()
        endif()
        if(GTA4_IV_DODGE)
            target_sources(gta4recomp PRIVATE "${GTA4_RUNTIME_DIR}/motion/ce_dodge.c")
            target_link_options(gta4recomp PRIVATE "-Wl,--wrap=L_0172D6A0")
        endif()
        if(GTA4_IV_GETUP AND GTA4_PASS953)
            target_sources(gta4recomp PRIVATE
                "${GTA4_RUNTIME_DIR}/motion/ce_getup.c"
                "${GTA4_RUNTIME_DIR}/motion/ce_phases.c"
                "${GTA4_RUNTIME_DIR}/motion/ce_pose.c"
                "${GTA4_RUNTIME_DIR}/motion/ce_sweep.c"
                "${GTA4_RUNTIME_DIR}/motion/iv_getup.c")
            target_include_directories(gta4recomp PRIVATE "${GTA4_RUNTIME_DIR}/motion")
            target_compile_definitions(gta4recomp PRIVATE GTA4_IV_GETUP=1)
            target_link_options(gta4recomp PRIVATE
                "-Wl,--wrap=L_01206EB0" "-Wl,--wrap=L_01206D30" "-Wl,--wrap=L_016013E0")
        endif()
        file(SHA256 "${GTA4_LIFTED_ARCHIVE}" _game_archive_sha)
    endif()
    set(_link_hashes "${_game_archive_sha}\n${_game_profile_sha}\n")
    foreach(_input IN LISTS GTA4_BUNDLED_SHARED_LIBS GTA4_FFMPEG_LIBS GTA4_ZLIB_NG_LIB)
        file(SHA256 "${_input}" _hash)
        string(APPEND _link_hashes "${_hash}\n")
    endforeach()
    set(_game_inputs "${CMAKE_CURRENT_BINARY_DIR}/fold8-link-inputs.sha256")
    file(CONFIGURE OUTPUT "${_game_inputs}" CONTENT "${_link_hashes}")
    set_property(TARGET gta4recomp APPEND PROPERTY LINK_DEPENDS "${_game_inputs}")
endif()

if(GTA4_ENABLE_ZLIB_NG)
    target_include_directories(gta4recomp BEFORE PRIVATE "${GTA4_ZLIB_NG_DIR}/include")
endif()

target_compile_options(gta4recomp PRIVATE
    -O3
    -fomit-frame-pointer
    -fno-math-errno
    -fno-trapping-math
    -fstrict-aliasing
    -fPIC
    -fvisibility=hidden
    -ffunction-sections
    -fdata-sections
    ${GTA4_ARM64_ISA_FLAGS_LIST}
    ${GTA4_LTO_FLAGS}
    -Wall
    -Wextra
    -Wno-unused-parameter
)

# Link with lld + ThinLTO and export Android Turnip/ANativeWindow symbols in .dynsym
# for dynamic resolution by libdxvk_d3d9.so via dlsym(RTLD_DEFAULT / RTLD_NOLOAD).
target_link_options(gta4recomp PRIVATE
    "-fuse-ld=lld"
    ${GTA4_LTO_FLAGS}
    "-Wl,--gc-sections"
    "-Wl,--undefined=gta4_wire_subsystem_hooks"
    "-Wl,--export-dynamic-symbol=gta4_android_get_vk_instance_proc_addr"
    "-Wl,--export-dynamic-symbol=gta4_android_get_vulkan_handle"
    "-Wl,--export-dynamic-symbol=gta4_android_is_using_turnip"
    "-Wl,--export-dynamic-symbol=gta4_android_get_native_window"
    "-Wl,--export-dynamic-symbol=gta4_android_acquire_window_v1"
    "-Wl,--export-dynamic-symbol=gta4_android_release_window_v1"
    "-Wl,--export-dynamic-symbol=gta4_android_get_window_size"
    "-Wl,--export-dynamic-symbol=gta4_android_get_refresh_millihz"
    "-Wl,--export-dynamic-symbol=gta4_android_get_surface_generation"
    "-Wl,--export-dynamic-symbol=gta4_android_wait_for_surface"
    "-Wl,--export-dynamic-symbol=gta4_android_begin_present"
    "-Wl,--export-dynamic-symbol=gta4_android_end_present"
    "-Wl,--export-dynamic-symbol=gta4_android_is_game_running"
)

if(GTA4_HAS_ADRENOTOOLS)
    target_compile_definitions(gta4recomp PRIVATE GTA4_HAVE_ADRENOTOOLS=1)
    target_link_libraries(gta4recomp PRIVATE adrenotools)
    add_dependencies(gta4recomp main_hook hook_impl file_redirect_hook gsl_alloc_hook)
endif()

set(GTA4_IV_FALL_OBJECT "" CACHE FILEPATH "Optional Motion Lab object from the matching CE lift")
if(GTA4_IV_FALL_OBJECT)
    if(NOT (GTA4_FOLD8_CE AND GTA4_LINK_LIFTED_ARCHIVE AND EXISTS "${GTA4_LIFTED_ARCHIVE}"))
        message(FATAL_ERROR "Counter fall requires the full CE archive")
    endif()
    # Resolve this single translation unit before the static library. No
    # change to the original archive, its dispatch table or native overrides.
    target_sources(gta4recomp PRIVATE "${GTA4_IV_FALL_OBJECT}" "${GTA4_RUNTIME_DIR}/motion/ce_fall.c")
    target_link_options(gta4recomp PRIVATE "-Wl,--wrap=L_01659FB0")
endif()
if(GTA4_LINK_LIFTED_ARCHIVE AND EXISTS "${GTA4_LIFTED_ARCHIVE}")
    message(STATUS "Linking prebuilt lifted ARM64 archive: ${GTA4_LIFTED_ARCHIVE}")
    add_library(gta4_lifted_arm64 STATIC IMPORTED GLOBAL)
    set_target_properties(gta4_lifted_arm64 PROPERTIES
        IMPORTED_LOCATION "${GTA4_LIFTED_ARCHIVE}"
    )
    if(GTA4_LINK_RUNTIME)
        target_compile_definitions(gta4recomp PRIVATE GTA4_LINK_RUNTIME=1)
        target_link_libraries(gta4recomp PRIVATE
            "-Wl,--start-group"
            gta4_lifted_arm64
            gta4_runtime
            "-Wl,--end-group"
        )
    else()
        target_link_libraries(gta4recomp PRIVATE gta4_lifted_arm64)
    endif()
else()
    message(WARNING "Lifted ARM64 archive not found at ${GTA4_LIFTED_ARCHIVE}; "
                    "build with fold8/checks/archive.py and set GTA4_LIFTED_ARCHIVE.")
    if(GTA4_LINK_RUNTIME)
        target_compile_definitions(gta4recomp PRIVATE GTA4_LINK_RUNTIME=1)
        target_link_libraries(gta4recomp PRIVATE gta4_runtime)
    endif()
endif()

if(GTA4_ENABLE_DXVK_NATIVE)
    target_compile_definitions(gta4recomp PRIVATE GTA4_ENABLE_DXVK_NATIVE=1)
    target_link_libraries(gta4recomp PRIVATE gta4_dxvk_d3d9_arm64)
endif()
if(GTA4_ENABLE_OPENAL)
    target_compile_definitions(gta4recomp PRIVATE GTA4_ENABLE_OPENAL=1)
    target_link_libraries(gta4recomp PRIVATE gta4_openal_arm64)
endif()
if(GTA4_ENABLE_SDL2)
    target_compile_definitions(gta4recomp PRIVATE GTA4_ENABLE_SDL2=1)
    target_link_libraries(gta4recomp PRIVATE gta4_sdl2_arm64)
endif()
if(GTA4_ENABLE_FFMPEG)
    target_compile_definitions(gta4recomp PRIVATE GTA4_ENABLE_FFMPEG=1)
    target_include_directories(gta4recomp PRIVATE "${GTA4_FFMPEG_DIR}/include")
    target_link_libraries(gta4recomp PRIVATE ${GTA4_FFMPEG_LIBS})
endif()
if(GTA4_ENABLE_ZLIB_NG)
    target_link_libraries(gta4recomp PRIVATE "${GTA4_ZLIB_NG_LIB}")
endif()

target_link_libraries(gta4recomp PRIVATE
    vulkan
    aaudio
    android
    log
    z
    dl
    m
)

# Stage prebuilt shared backends (libSDL2.so, libdxvk_d3d9.so, libopenal.so) alongside libgta4recomp.so
foreach(_shared_lib IN LISTS GTA4_BUNDLED_SHARED_LIBS)
    if(GTA4_FOLD8_CE AND NOT CMAKE_LIBRARY_OUTPUT_DIRECTORY AND NOT CMAKE_CONFIGURATION_TYPES)
        # Refill a missing or stale stage even when the link was a no-op.
        get_filename_component(_name "${_shared_lib}" NAME)
        configure_file("${_shared_lib}" "${CMAKE_CURRENT_BINARY_DIR}/${_name}" COPYONLY)
    endif()
    add_custom_command(TARGET gta4recomp POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
            "${_shared_lib}"
            "$<TARGET_FILE_DIR:gta4recomp>/"
        COMMENT "Staging ${_shared_lib} into $<TARGET_FILE_DIR:gta4recomp>"
    )
endforeach()
