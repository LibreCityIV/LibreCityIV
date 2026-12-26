#!/usr/bin/env bash
# Exercise DXVK through SDL2 and Metal without any game data, profile or device.
set -euo pipefail

root="$(cd "$(dirname "$0")/../.." && pwd)"
dxvk="${GTA4_DEPS_MAC_DIR:-$root/build/deps_mac}/dxvk"
sdk="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-$HOME/Library/Android/sdk}}"
vk="$sdk/emulator/lib64/vulkan"
loader="${1:-$vk/libvulkan.dylib}"
icd="${2:-$vk/MoltenVK_icd.json}"
if [[ $# != 0 && $# != 2 ]]; then
    echo "Usage: $0 [/path/to/libvulkan.dylib /path/to/MoltenVK_icd.json]" >&2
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
# shellcheck disable=SC2046
xcrun clang++ -std=c++17 -Wall -Wextra -I"$dxvk/include/dxvk" \
    $(sdl2-config --cflags) "$root/tools/macos/check_d3d9.cpp" \
    -L"$dxvk/lib" -ldxvk_d3d9 "-Wl,-rpath,$dxvk/lib" $(sdl2-config --libs) -o "$work/check"
cd "$work"
# The loader handles VK_KHR_portability_enumeration. Opening the ICD directly
# can fail even when a bare Vulkan surface test with that ICD succeeds.
export VK_DRIVER_FILES="$icd" VK_ICD_FILENAMES="$icd"
export DXVK_STATE_CACHE_PATH="$work" DXVK_LOG_PATH="$work" DXVK_LOG_LEVEL=warn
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
