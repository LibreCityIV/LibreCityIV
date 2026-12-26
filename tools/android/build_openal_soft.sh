#!/usr/bin/env bash
# Build libopenal.so with Oboe and OpenSL ES for Android arm64-v8a.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/build_env.sh"

SRC_DIR="${BUILD_ROOT}/openal-soft"
OBOE_SRC="${BUILD_ROOT}/oboe"
JOBS="${GTA4_JOBS:-16}"

OUT_ARM64="${DEPS_ARM64}/openal-soft"

require_android_inputs "${SRC_DIR}/CMakeLists.txt" "${OBOE_SRC}/CMakeLists.txt"

echo "=== Building OpenAL Soft for Android arm64-v8a (Oboe/AAudio + OpenSLES + NEON) ==="
work="${BUILD_ROOT}/build_openal_arm64_shared"
stage="${BUILD_ROOT}/stage_arm64/openal-soft"
rm -rf "${work}" "${stage}"
mkdir -p "${work}" "${stage}"

cmake -G Ninja \
    -S "${SRC_DIR}" \
    -B "${work}" \
    -DCMAKE_TOOLCHAIN_FILE="${TOOLCHAIN_CMAKE}" \
    -DANDROID_ABI=arm64-v8a \
    -DANDROID_PLATFORM=android-29 \
    -DANDROID_STL=c++_static \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_C_FLAGS="-O3 -fPIC -march=armv8.2-a+crypto+fp16+dotprod+rcpc ${GTA4_ANDROID_PATH_FLAGS:-}" \
    -DCMAKE_CXX_FLAGS="-O3 -fPIC -march=armv8.2-a+crypto+fp16+dotprod+rcpc ${GTA4_ANDROID_PATH_FLAGS:-}" \
    -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
    -DCMAKE_INSTALL_PREFIX="${stage}" \
    -DCMAKE_INSTALL_LIBDIR=lib \
    -DLIBTYPE=SHARED \
    -DOBOE_SOURCE="${OBOE_SRC}" \
    -DALSOFT_INSTALL=ON \
    -DALSOFT_REQUIRE_OBOE=ON \
    -DALSOFT_BACKEND_OBOE=ON \
    -DALSOFT_REQUIRE_OPENSL=ON \
    -DALSOFT_BACKEND_OPENSL=ON \
    -DALSOFT_REQUIRE_NEON=ON \
    -DALSOFT_CPUEXT_NEON=ON \
    -DALSOFT_UTILS=OFF \
    -DALSOFT_NO_CONFIG_UTIL=ON \
    -DALSOFT_EXAMPLES=OFF \
    -DALSOFT_TESTS=OFF \
    -DALSOFT_INSTALL_CONFIG=OFF \
    -DALSOFT_INSTALL_HRTF_DATA=OFF \
    -DALSOFT_INSTALL_AMBDEC_PRESETS=OFF \
    -DALSOFT_INSTALL_EXAMPLES=OFF \
    -DALSOFT_INSTALL_UTILS=OFF \
    -DALSOFT_UPDATE_BUILD_VERSION=OFF \
    -DALSOFT_BACKEND_WAVE=ON

cmake --build "${work}" -j "${JOBS}"
cmake --install "${work}"

rm -rf "${OUT_ARM64}"
mkdir -p "${OUT_ARM64}"
cp -a "${stage}/." "${OUT_ARM64}/"

verify_arm64_files "${OUT_ARM64}/lib/libopenal.so"
