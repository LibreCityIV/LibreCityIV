# Shared by the native dependency builds. Android-only runs keep all products
# inside the private build root and do not touch the normal build directories.
NDK_HOME="${ANDROID_NDK_HOME:-/opt/android-ndk/current}"
TOOLCHAIN_CMAKE="${NDK_HOME}/build/cmake/android.toolchain.cmake"
TOOLCHAIN_BIN="${NDK_HOME}/toolchains/llvm/prebuilt/$(uname -s | tr '[:upper:]' '[:lower:]')-x86_64/bin"
ANDROID_ONLY="${GTA4_ANDROID_ONLY:-0}"
if [[ "${ANDROID_ONLY}" == 1 ]]; then
    BUILD_ROOT="${GTA4_BUILD_ROOT:?Set GTA4_BUILD_ROOT to a private Android build directory}"
    DEPS_ARM64="${BUILD_ROOT}/deps"
else
    BUILD_ROOT="${GTA4_BUILD_ROOT:-/tmp/gta4_deps_build}"
    DEPS_ARM64="${REPO_ROOT}/build/android_arm64/deps"
fi

verify_arm64_files() {
    local lib
    for lib in "$@"; do
        "${TOOLCHAIN_BIN}/llvm-readelf" -h "$lib" | awk '
            /Machine:/ && !/AArch64/ { bad++ }
            /Machine:.*AArch64/ { count++ }
            END { exit (bad || !count) }
        ' || { echo "[ERR] Expected AArch64: $lib" >&2; return 1; }
        echo "[OK] AArch64: $lib"
    done
}
