#!/usr/bin/env bash
# Build zlib-ng with the zlib API for Android arm64-v8a.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/build_env.sh"

SRC_DIR="${BUILD_ROOT}/zlib-ng"
JOBS="${GTA4_JOBS:-16}"

OUT_ARM64="${DEPS_ARM64}/zlib-ng"

require_android_inputs "${SRC_DIR}/CMakeLists.txt"

echo "=== Building zlib-ng for Android arm64-v8a (NEON + ARMv8 CRC32) ==="
WORK_ARM64="${BUILD_ROOT}/build_zlib_ng_arm64"
STAGE_ARM64="${BUILD_ROOT}/stage_arm64/zlib-ng"
rm -rf "${WORK_ARM64}" "${STAGE_ARM64}"
mkdir -p "${WORK_ARM64}" "${STAGE_ARM64}"

cmake -G Ninja \
    -S "${SRC_DIR}" \
    -B "${WORK_ARM64}" \
    -DCMAKE_TOOLCHAIN_FILE="${TOOLCHAIN_CMAKE}" \
    -DANDROID_ABI=arm64-v8a \
    -DANDROID_PLATFORM=android-29 \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_C_FLAGS="-O3 -fPIC -march=armv8.2-a+crypto+fp16+dotprod+rcpc ${GTA4_ANDROID_PATH_FLAGS:-}" \
    -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
    -DCMAKE_INSTALL_PREFIX="${STAGE_ARM64}" \
    -DCMAKE_INSTALL_LIBDIR=lib \
    -DBUILD_SHARED_LIBS=OFF \
    -DZLIB_COMPAT=ON \
    -DZLIB_ENABLE_TESTS=OFF \
    -DZLIBNG_ENABLE_TESTS=OFF \
    -DWITH_GTEST=OFF \
    -DWITH_OPTIM=ON \
    -DWITH_NEON=ON \
    -DWITH_ACLE=ON

cmake --build "${WORK_ARM64}" -j "${JOBS}"
cmake --install "${WORK_ARM64}"

rm -rf "${OUT_ARM64}"
mkdir -p "${OUT_ARM64}"
cp -a "${STAGE_ARM64}/." "${OUT_ARM64}/"

verify_arm64_files "${OUT_ARM64}/lib/libz.a"
