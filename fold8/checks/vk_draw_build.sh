#!/usr/bin/env bash
# Build DXVK from a read-only stage 1 cache. No game files or shader tools.
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")" && pwd -P)"
repo="$(cd "$here/../.." && pwd -P)"
die() { echo "$*" >&2; exit 1; }
game=0
gpu=none
usage='Usage: vk_draw_build.sh [--game | --gpu-capture | --gpu-post] STAGE1_ANDROID NEW_DIRECTORY'
case "${1:-}" in
    --game) game=1; shift ;;
    --gpu-capture) game=1; gpu=capture; shift ;;
    --gpu-post) game=1; gpu=post; shift ;;
    --*) die "$usage" ;;
esac
[[ $# == 2 ]] || die "$usage"
stage="$(cd "$1" && pwd -P)"
out="$(python3 -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).resolve())' "$2")"
case "$out/" in "$repo/"*|"$stage/"*) die 'Choose OUT outside the repository and stage 1';; esac
export GTA4_BUILD_ROOT="$out"
export SOURCE_DATE_EPOCH=946684800 TZ=UTC LC_ALL=C
unset CFLAGS CXXFLAGS ASFLAGS LDFLAGS CPATH C_INCLUDE_PATH CPLUS_INCLUDE_PATH
unset CCC_OVERRIDE_OPTIONS DEPENDENCIES_OUTPUT COMPILER_PATH
: "${ANDROID_NDK_HOME:?Set ANDROID_NDK_HOME to the stage 1 NDK}"
source "$repo/tools/android/build_env.sh"
export PATH="$TOOLCHAIN_BIN:$PATH" PKG_CONFIG_LIBDIR="$out/pkgconfig"
unset PKG_CONFIG_PATH DESTDIR
for tool in ninja meson pkg-config glslangValidator shasum tar aarch64-linux-android29-clang++; do
    command -v "$tool" >/dev/null || die "Missing tool: $tool"
done

mkdir "$out"
mkdir "$out/deps" "$PKG_CONFIG_LIBDIR"
variant=trace
if (( game )); then variant=game; fi
if [[ $gpu != none ]]; then variant="gpu-$gpu"; fi
manifest=("$out" "$variant" --stage "$stage")
python3 -B "$here/native_inputs.py" begin "${manifest[@]}"
while read -r name sha url; do
    [[ "$name" == dxvk || "$name" == dxvk/* ]] || continue
    archive="$stage/sources/$sha"
    printf '%s  %s\n' "$sha" "$archive" | shasum -a 256 -c -
    mkdir -p "$out/$name"
    tar -xf "$archive" -C "$out/$name" --strip-components=1
done < "$here/android_sources.txt"
python3 -B "$repo/tools/android/apply_dxvk_android_patch.py" "$out/dxvk"
for lib in DirectXMath ffmpeg libadrenotools openal-soft sdl2 zlib-ng; do
    [[ -d "$stage/deps/$lib" ]] || die "Missing stage 1 dependency: $lib"
    ln -s "$stage/deps/$lib" "$out/deps/$lib"
done
# Stage 1's SDL pkg-config file still refers to its old installation prefix.
awk -v prefix="$out/deps/sdl2" '/^prefix=/ { $0 = "prefix=" prefix } { print }' \
    "$out/deps/sdl2/lib/pkgconfig/sdl2.pc" > "$PKG_CONFIG_LIBDIR/sdl2.pc"
printf "[properties]\npkg_config_libdir = '%s'\n" "$PKG_CONFIG_LIBDIR" > "$out/sdl.ini"
if (( ! game )); then python3 -B "$here/vk_draw_patch.py" "$out/dxvk"; fi
if [[ $gpu != none ]]; then
    python3 -B "$here/gpu_pass_patch.py" "$out/dxvk"
    if [[ $gpu == post ]]; then
        python3 -B "$here/gpu_shader_post.py" --dxvk "$out/dxvk"
    else
        python3 -B "$here/gpu_shader_patch.py" "$out/dxvk"
    fi
elif (( game )); then
    python3 -B "$here/gpu_shader_post.py" --dxvk "$out/dxvk" --game
    # This isolated Lab3 experiment pairs the bridge and DXVK at build time.
    (cd "$repo" && shasum -a 256 -c - <<'BOX_INPUTS'
4b53169f4844385d1e11c774419a712ede9e726a34e90e12341d9afabc91b568  fold8/checks/shadow_box_patch.py
dfd9ad7f778e5b687fba8a5daad3a362b58af55c5b566076c884cd83547adaaa  fold8/checks/shadow_box.inc
363b4276b7ac3128ae115edc3706146ea0723c8aa1132146c2af9241189fe80e  runtime/d3d9_bridge/fold8_shadow_box.h
d80456858dbe3106a58007fb168d656516ba025c61f7e44a734862156b340214  runtime/d3d9_bridge/fold8_shadow_span.h
cfa6d114c0799ea6b2fa4125f866b72f8e7277249312233341125d0354ace69b  runtime/d3d9_bridge/fold8_shadow_gen.h
BOX_INPUTS
    )
    python3 -B "$here/shadow_box_patch.py" --dxvk "$out/dxvk" --generations
fi
cd "$out"
meson setup "$out/build" "$out/dxvk" --wrap-mode=nodownload \
        --cross-file "$repo/tools/android/meson_dxvk_arm64.txt" --cross-file "$out/sdl.ini" \
        --buildtype=release --prefix="$out/deps/dxvk" --libdir=lib \
        -Denable_d3d9=true -Denable_dxgi=false -Denable_d3d8=false \
        -Denable_d3d10=false -Denable_d3d11=false -Dnative_sdl2=enabled \
        -Dnative_sdl3=disabled -Dnative_glfw=disabled -Dnative_xcb=disabled -Dnative_wayland=disabled
ninja -C build -j "${GTA4_JOBS:-5}" install
so="$out/deps/dxvk/lib/libdxvk_d3d9.so"
verify_arm64_files "$so"
"$TOOLCHAIN_BIN/llvm-nm" -D --defined-only "$so" | awk -v game="$game" -v gpu="$gpu" '
    $NF == "Direct3DCreate9" { d3d9++ }
    $NF == "Direct3DCreate9Ex" { d3d9ex++ }
    $NF == "gta4_dxvk_window_api_v1" { window++ }
    $NF == "fold8_dxvk_marker" { marker++ }
    $NF == "fold8_post_control" { post++ }
    $NF == "fold8_post_init_v1" { init++ }
    END { exit !(d3d9 && d3d9ex && window && (game ? !marker : marker) &&
                 (gpu == "post" ? post : !post) && (game && gpu != "capture" ? init : !init)) }
' || die 'Missing D3D9 exports'
python3 -B "$here/native_inputs.py" finish "${manifest[@]}"
shasum -a 256 "$so"
echo "For apk.py use --deps $out/deps"
