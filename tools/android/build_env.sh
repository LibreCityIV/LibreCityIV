# Both Android build wrappers supply a private root outside the checkout.
NDK_HOME="${ANDROID_NDK_HOME:-/opt/android-ndk/current}"
TOOLCHAIN_CMAKE="${NDK_HOME}/build/cmake/android.toolchain.cmake"
# The NDK uses this host directory on macOS (including Apple silicon) and Linux.
TOOLCHAIN_BIN="${NDK_HOME}/toolchains/llvm/prebuilt/$(uname -s | tr '[:upper:]' '[:lower:]')-x86_64/bin"

missing_android_input() {
    echo "Missing Android build input: $1" >&2
    echo "Run bash fold8/checks/android_deps.sh NEW_DIRECTORY" >&2
    exit 1
}

require_android_inputs() {
    local path
    for path in "$@"; do
        [[ -f "$path" ]] || missing_android_input "$path"
    done
}

[[ -n "${GTA4_BUILD_ROOT:-}" ]] || missing_android_input GTA4_BUILD_ROOT
BUILD_ROOT="${GTA4_BUILD_ROOT}"
DEPS_ARM64="${BUILD_ROOT}/deps"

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
