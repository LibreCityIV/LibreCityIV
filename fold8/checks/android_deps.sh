#!/usr/bin/env bash
# Build the Android dependencies in a NEW directory outside the clone.
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")" && pwd -P)"
repo="$(cd "$here/../.." && pwd -P)"
: "${ANDROID_NDK_HOME:?Set ANDROID_NDK_HOME to an installed NDK}"
test -f "$ANDROID_NDK_HOME/build/cmake/android.toolchain.cmake" || { echo "Invalid NDK" >&2; exit 1; }
for tool in cmake ninja meson pkg-config glslangValidator make curl tar shasum python3 patch; do
    command -v "$tool" >/dev/null || { echo "Missing tool: $tool" >&2; exit 1; }
done
dest="$(python3 -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).resolve())' "${1:?Usage: bash android_deps.sh NEW_DIRECTORY}")"
case "$dest/" in "$repo/"*) echo 'Choose a destination outside the repository' >&2; exit 1;; esac
mkdir "$dest"
export GTA4_BUILD_ROOT="$dest/work" GTA4_FOLD8_CE=1 GTA4_JOBS="${GTA4_JOBS:-5}"
export SOURCE_DATE_EPOCH=946684800 TZ=UTC LC_ALL=C
unset CFLAGS CXXFLAGS ASFLAGS LDFLAGS CPATH C_INCLUDE_PATH CPLUS_INCLUDE_PATH
unset CCC_OVERRIDE_OPTIONS DEPENDENCIES_OUTPUT COMPILER_PATH DESTDIR PKG_CONFIG_PATH
mkdir "$dest/sources" "$GTA4_BUILD_ROOT"
# NDK release targets still get -g. C++ lambda debug names and SDL's
# assertions can otherwise retain the original checkout or installation path.
GTA4_ANDROID_PATH_FLAGS="-gline-tables-only -fdebug-compilation-dir=."
map_android_path() {
    local path="$1" alias_path="${1#/private}"
    GTA4_ANDROID_PATH_FLAGS+=" \"-ffile-prefix-map=$path=$2\""
    # CMake on macOS can shorten /private/tmp and /private/var before
    # passing __FILE__ to Clang. Map both names only for the same directory.
    if [[ "$path" == /private/* && "$path" -ef "$alias_path" ]]; then
        GTA4_ANDROID_PATH_FLAGS+=" \"-ffile-prefix-map=$alias_path=$2\""
    fi
}
map_android_path "$GTA4_BUILD_ROOT" ./deps
map_android_path "$ANDROID_NDK_HOME" ./ndk
export GTA4_ANDROID_PATH_FLAGS
python3 -B "$here/native_inputs.py" begin "$dest" game
while read -r name sha url; do
    echo "Preparing $name"
    archive="$dest/sources/$sha"
    if [[ -n "${ANDROID_SOURCE_CACHE:-}" ]]; then
        cp "$ANDROID_SOURCE_CACHE/$sha" "$archive"
    else
        curl -fsSL --retry 3 --connect-timeout 15 --max-time 180 "$url" -o "$archive"
    fi
    printf '%s  %s\n' "$sha" "$archive" | shasum -a 256 -c -
    mkdir -p "$GTA4_BUILD_ROOT/$name"
    tar -xf "$archive" -C "$GTA4_BUILD_ROOT/$name" --strip-components=1
done < "$here/android_sources.txt"
for step in sdl2_dxvk zlib_ng openal_soft ffmpeg; do
    echo "Building $step"
    bash "$repo/tools/android/build_$step.sh" >"$dest/$step.log" 2>&1 || {
        tail -40 "$dest/$step.log" >&2
        exit 1
    }
done
mv "$GTA4_BUILD_ROOT/deps" "$dest/deps"
python3 -B "$here/native_inputs.py" finish "$dest" game
echo "Android dependencies ready in $dest/deps"
