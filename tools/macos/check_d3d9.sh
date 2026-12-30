#!/usr/bin/env bash
# Exercise DXVK through SDL2 and Metal without any game data, profile or device.
set -euo pipefail

root="$(cd "$(dirname "$0")/../.." && pwd)"
logical=0
if [[ ${1:-} == --logical ]]; then logical=1; shift; fi
dxvk="${GTA4_DEPS_MAC_DIR:-$root/build/deps_mac}/dxvk"
sdk="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-$HOME/Library/Android/sdk}}"
vk="$sdk/emulator/lib64/vulkan"
loader="${1:-$vk/libvulkan.dylib}"
icd="${2:-$vk/MoltenVK_icd.json}"
if [[ $# != 0 && $# != 2 ]]; then
    echo "Usage: $0 [--logical] [/path/to/libvulkan.dylib /path/to/MoltenVK_icd.json]" >&2
    exit 2
fi
if [[ ! -r "$dxvk/lib/libdxvk_d3d9.dylib" ]]; then
    echo "Build native DXVK first with tools/macos/build_macos_deps.sh" >&2
    exit 2
fi
if [[ ! -r "$loader" || ! -r "$icd" || "$loader" != /* || "$icd" != /* ]]; then
    echo "Provide absolute paths to a Vulkan loader and a MoltenVK ICD manifest." >&2
    exit 2
fi

work="$(mktemp -d "${TMPDIR:-/tmp}/d3d9-check.XXXXXXXX")"
trap 'rm -rf "$work"' EXIT
# MacVisual and DXVK's SDL2 WSI both look up SDL at run time, including
# installations outside Homebrew.
sdl_lib="$(sdl2-config --prefix)/lib"
# shellcheck disable=SC2046
xcrun clang++ -std=c++17 -Wall -Wextra -I"$dxvk/include/dxvk" \
    $(sdl2-config --cflags) "$root/tools/macos/check_d3d9.cpp" \
    -L"$dxvk/lib" -ldxvk_d3d9 "-Wl,-rpath,$dxvk/lib" "-Wl,-rpath,$sdl_lib" \
    $(sdl2-config --libs) -o "$work/check"
cd "$work"
# The loader handles VK_KHR_portability_enumeration. Opening the ICD directly
# can fail even when a bare Vulkan surface test with that ICD succeeds.
export VK_DRIVER_FILES="$icd" VK_ICD_FILENAMES="$icd"
export DXVK_STATE_CACHE_PATH="$work" DXVK_SHADER_CACHE_PATH="$work"
export DXVK_LOG_PATH="$work" DXVK_LOG_LEVEL=warn
if (( logical )); then export DXVK_SHADER_DUMP_PATH="$work"; fi
python3 - "$work/check" "$loader" <<'PY'
import subprocess
import sys

try:
    result = subprocess.run(sys.argv[1:], timeout=45)
except subprocess.TimeoutExpired:
    sys.exit("D3D9 probe timed out")
if result.returncode < 0:
    sys.exit(f"D3D9 probe terminated by signal {-result.returncode}")
sys.exit(result.returncode)
PY
if (( logical )); then
    # The test pixel shader needs no addresses. A valid Vulkan module
    # can still declare physical addressing and trigger MoltenVK #2876.
    if [[ -n ${ANDROID_NDK_HOME:-} ]]; then
        PATH="$PATH:$ANDROID_NDK_HOME/shader-tools/darwin-x86_64"
    fi
    shaders=(fs.*.spv)
    if [[ ${#shaders[@]} != 1 || ! -f ${shaders[0]} ]]; then
        echo 'Expected one translated D3D9 pixel shader' >&2
        exit 1
    fi
    spirv-val --target-env vulkan1.3 --scalar-block-layout --uniform-buffer-standard-layout "${shaders[0]}"
    spirv-dis "${shaders[0]}" -o shader.txt
    if ! grep -Fq 'OpMemoryModel Logical Vulkan' shader.txt ||
        grep -Fq 'OpCapability PhysicalStorageBufferAddresses' shader.txt; then
        echo 'Unexpected physical addressing for a simple color shader' >&2
        exit 1
    fi
    echo 'D3D9 ps_3_0 Logical Vulkan, PASS'
fi
