# Optional SwARc experiment. All third-party trees are external and pre-fetched.
cmake_minimum_required(VERSION 3.25)
project(pe32_probe LANGUAGES C CXX)
include(FetchContent)
set(FETCHCONTENT_FULLY_DISCONNECTED ON)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(RECOMP_ROOT "${SWARC}")
set(win32 "${SWARC}/platforms/win32")

if(ANDROID)
    # Only the arithmetic helpers used by the generated C++.
    if(NOT EXISTS "${FETCHCONTENT_SOURCE_DIR_SOFTFLOAT}/source/include/softfloat.h")
        message(FATAL_ERROR "Set FETCHCONTENT_SOURCE_DIR_SOFTFLOAT")
    endif()
    add_compile_options(-fno-stack-protector -ffunction-sections -fdata-sections)
    include("${SWARC}/cmake/softfloat.cmake")
    add_library(fp STATIC "${SWARC}/src/x86/sse.cpp" "${SWARC}/src/x86/sse_ext.cpp"
                          "${SWARC}/src/x86/x87.cpp")
    target_include_directories(fp PRIVATE "${SWARC}/src" "${win32}/src")
    target_compile_options(fp PRIVATE -mno-outline-atomics -fno-exceptions -fno-rtti)
    target_link_libraries(fp PRIVATE softfloat)
else()
    # Host lifter and PE reader without the SDL application.
    if(NOT EXISTS "${FETCHCONTENT_SOURCE_DIR_ZYDIS}/CMakeLists.txt" OR
       NOT EXISTS "${ZYAN_ZYCORE_PATH}/CMakeLists.txt")
        message(FATAL_ERROR "Set FETCHCONTENT_SOURCE_DIR_ZYDIS and ZYAN_ZYCORE_PATH")
    endif()
    set(ZYDIS_BUILD_TESTS OFF CACHE BOOL "")
    set(ZYDIS_BUILD_MAN OFF CACHE BOOL "")
    set(runtime "${SWARC}/src/runtime")
    add_library(recomp_base STATIC "${runtime}/env.cpp" "${runtime}/guest_alloc.cpp"
        "${runtime}/guest_memory.cpp" "${runtime}/lazy_mem.cpp" "${runtime}/log.cpp"
        "${runtime}/pacing.cpp" "${runtime}/platform.cpp" "${runtime}/write_watch.cpp")
    target_include_directories(recomp_base PUBLIC "${SWARC}/src")
    add_subdirectory("${SWARC}/tools/lifter_x86" lifter)
    target_sources(recomp_lift PRIVATE "${win32}/lifter/pe_reader.cpp"
        "${win32}/src/win32/pe_image.cpp" "${win32}/src/win32/unwind.cpp")
    target_include_directories(recomp_lift PRIVATE "${win32}/src" "${SWARC}/tools/lifter_x86")
endif()
