#!/usr/bin/env bash
# Build the minimal LGPL FFmpeg static libraries for Android arm64-v8a.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/build_env.sh"
CC_ARM64="${TOOLCHAIN_BIN}/aarch64-linux-android29-clang"
CXX_ARM64="${TOOLCHAIN_BIN}/aarch64-linux-android29-clang++"
AR_ARM64="${TOOLCHAIN_BIN}/llvm-ar"
RANLIB_ARM64="${TOOLCHAIN_BIN}/llvm-ranlib"
STRIP_ARM64="${TOOLCHAIN_BIN}/llvm-strip"
NM_ARM64="${TOOLCHAIN_BIN}/llvm-nm"

FFMPEG_SRC="${BUILD_ROOT}/ffmpeg"
JOBS="${GTA4_JOBS:-16}"

OUT_ARM64="${DEPS_ARM64}/ffmpeg"

require_android_inputs "${FFMPEG_SRC}/configure"

COMMON_FLAGS=(
    --enable-static
    --disable-shared
    --enable-pic
    --disable-programs
    --disable-doc
    --disable-avdevice
    --disable-postproc
    --disable-avfilter
    --disable-network
    --disable-autodetect
    --disable-zlib
    --disable-bzlib
    --disable-lzma
    --disable-iconv
    --disable-everything
    --enable-pthreads
    --enable-swscale
    --enable-swresample
    --enable-protocol=file
    --enable-demuxer=bink,asf,wav,mp3,ogg
    --enable-parser=vc1,mpegaudio,aac
    --enable-decoder=bink,binkaudio_dct,binkaudio_rdft,wmav1,wmav2,wmapro,wmv3,vc1,mp3,aac,pcm_s16le
)

echo "=== Building FFmpeg for Android arm64-v8a (android-29, NEON) ==="
WORK_ARM64="${BUILD_ROOT}/build_ffmpeg_arm64"
STAGE_ARM64="${BUILD_ROOT}/stage_arm64/ffmpeg"
rm -rf "${WORK_ARM64}" "${STAGE_ARM64}"
mkdir -p "${WORK_ARM64}" "${STAGE_ARM64}"

cd "${WORK_ARM64}"
prefix="${STAGE_ARM64}"
destdir="${DESTDIR:-}"
if [[ "${GTA4_FOLD8_CE:-0}" == 1 ]]; then
    # FFmpeg embeds the entire configure command in each library. Use
    # tool names and a stable prefix, staging the result under the build root.
    export PATH="${TOOLCHAIN_BIN}:$PATH"
    prefix=/ffmpeg
    destdir="${STAGE_ARM64%/*}"
    CC_ARM64="${CC_ARM64##*/}"
    CXX_ARM64="${CXX_ARM64##*/}"
    AR_ARM64="${AR_ARM64##*/}"
    RANLIB_ARM64="${RANLIB_ARM64##*/}"
    STRIP_ARM64="${STRIP_ARM64##*/}"
    NM_ARM64="${NM_ARM64##*/}"
    COMMON_FLAGS+=(--disable-debug)
fi
"${FFMPEG_SRC}/configure" \
    --prefix="${prefix}" \
    --enable-cross-compile \
    --arch=aarch64 \
    --cpu=armv8.2-a \
    --target-os=android \
    --enable-neon \
    --enable-asm \
    --cc="${CC_ARM64}" \
    --cxx="${CXX_ARM64}" \
    --ar="${AR_ARM64}" \
    --ranlib="${RANLIB_ARM64}" \
    --strip="${STRIP_ARM64}" \
    --nm="${NM_ARM64}" \
    --extra-cflags="-O3 -fPIC -fvisibility=hidden -ffunction-sections -fdata-sections -march=armv8.2-a+crypto+fp16+dotprod+rcpc" \
    "${COMMON_FLAGS[@]}"

make -j"${JOBS}"
make install DESTDIR="${destdir}"

rm -rf "${OUT_ARM64}"
mkdir -p "${OUT_ARM64}"
cp -a "${STAGE_ARM64}/." "${OUT_ARM64}/"

verify_arm64_files "${OUT_ARM64}/lib/"{libavcodec,libavformat,libavutil,libswresample,libswscale}.a
