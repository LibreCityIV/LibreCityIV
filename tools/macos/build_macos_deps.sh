#!/usr/bin/env bash
# tools/macos/build_macos_deps.sh
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Only build_visual.sh supplies disposable sources and an external installation.
: "${GTA4_MAC_DEPS_BUILD_ROOT:?Use build_visual.sh --sources with a private build directory}"

if [[ "$(uname -s)" != "Darwin" ]]; then
    echo "[ERR] build_macos_deps.sh must be run on macOS (Darwin)." >&2
    exit 1
fi

BUILD_ROOT="$GTA4_MAC_DEPS_BUILD_ROOT"
DEFAULT_JOBS="$(sysctl -n hw.ncpu 2>/dev/null || echo 8)"
JOBS="${GTA4_JOBS:-$DEFAULT_JOBS}"
BREW_PREFIX="${GTA4_BREW_PREFIX:-/opt/homebrew}"
MAC_CPU="${GTA4_MAC_CPU:-native}"

ZLIB_SRC="${BUILD_ROOT}/zlib-ng"
DXMATH_SRC="${BUILD_ROOT}/DirectXMath"
DXVK_SRC="${BUILD_ROOT}/dxvk"
DEPS_MAC="${BUILD_ROOT}/install"
PATCHER="${SCRIPT_DIR}/apply_dxvk_macos_patch.py"

if [[ "${GTA4_MAC_LOCAL_DEPS:-0}" != 1 || ! -f "${ZLIB_SRC}/CMakeLists.txt" ||
      ! -d "${DXMATH_SRC}/Inc" || ! -f "${DXVK_SRC}/meson.build" ]]; then
    echo "[ERR] Use build_visual.sh --sources with local zlib-ng, DirectXMath and DXVK" >&2
    exit 1
fi

for cmd in cmake ninja meson glslangValidator pkg-config python3 install_name_tool nm; do
    if ! command -v "${cmd}" >/dev/null 2>&1; then
        echo "[ERR] Missing required tool '${cmd}'. Install it before building the visual harness." >&2
        exit 1
    fi
done

# 2. Build static zlib-ng (ZLIB_COMPAT=ON)
echo ""
echo "=== [1/4] Building zlib-ng for macOS (${MAC_CPU}) ==="
ZLIB_WORK="${BUILD_ROOT}/build_zlib_ng_mac"
ZLIB_STAGE="${BUILD_ROOT}/stage_mac/zlib-ng"
rm -rf "${ZLIB_WORK}" "${ZLIB_STAGE}"
mkdir -p "${ZLIB_WORK}" "${ZLIB_STAGE}"

cmake -G Ninja \
    -S "${ZLIB_SRC}" \
    -B "${ZLIB_WORK}" \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_C_COMPILER=/usr/bin/clang \
    -DCMAKE_C_FLAGS="-O3 -mcpu=${MAC_CPU} -fPIC" \
    -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
    -DCMAKE_INSTALL_PREFIX="${ZLIB_STAGE}" \
    -DCMAKE_INSTALL_LIBDIR=lib \
    -DBUILD_SHARED_LIBS=OFF \
    -DZLIB_COMPAT=ON \
    -DZLIB_ENABLE_TESTS=OFF \
    -DZLIBNG_ENABLE_TESTS=OFF \
    -DWITH_GTEST=OFF \
    -DWITH_OPTIM=ON \
    -DWITH_NEON=ON \
    -DWITH_ACLE=ON

cmake --build "${ZLIB_WORK}" -j "${JOBS}"
cmake --install "${ZLIB_WORK}"

# 3. Patch & build dxvk-native 3.2.0
echo ""
echo "=== [2/4] Patching & Building dxvk-native 3.2.0 for macOS MoltenVK ==="
python3 "${PATCHER}" "${DXVK_SRC}"

DXVK_WORK="${BUILD_ROOT}/build_dxvk_mac"
DXVK_STAGE="${BUILD_ROOT}/stage_mac/dxvk"
rm -rf "${DXVK_WORK}" "${DXVK_STAGE}"
mkdir -p "${DXVK_WORK}" "${DXVK_STAGE}"

(
    export PKG_CONFIG_PATH="${BREW_PREFIX}/lib/pkgconfig:${BREW_PREFIX}/opt/sdl2/lib/pkgconfig:${PKG_CONFIG_PATH:-}"
    export CC=/usr/bin/clang
    export CXX=/usr/bin/clang++
    export CFLAGS="-O3 -mcpu=${MAC_CPU} -I${BREW_PREFIX}/include"
    export CXXFLAGS="-O3 -mcpu=${MAC_CPU} -I${BREW_PREFIX}/include"
    meson setup "${DXVK_WORK}" "${DXVK_SRC}" \
        --buildtype=release \
        --wrap-mode=nodownload \
        --prefix="${DXVK_STAGE}" \
        --libdir=lib \
        -Dcpp_std=c++17 \
        -Denable_d3d9=true \
        -Denable_dxgi=false \
        -Denable_d3d8=false \
        -Denable_d3d10=false \
        -Denable_d3d11=false \
        -Dnative_sdl2=enabled \
        -Dnative_sdl3=disabled \
        -Dnative_glfw=disabled \
        -Dnative_xcb=disabled \
        -Dnative_wayland=disabled
)
ninja -C "${DXVK_WORK}" -j "${JOBS}"
ninja -C "${DXVK_WORK}" install

# Fix install_name on libdxvk_d3d9.dylib to @rpath/libdxvk_d3d9.dylib
DXVK_REAL_DYLIB="$(python3 -c '
import os, sys
lib_dir = sys.argv[1]
cand = os.path.join(lib_dir, "libdxvk_d3d9.dylib")
if os.path.exists(cand):
    print(os.path.realpath(cand))
else:
    for fn in sorted(os.listdir(lib_dir)):
        if fn.startswith("libdxvk_d3d9") and fn.endswith(".dylib"):
            print(os.path.realpath(os.path.join(lib_dir, fn)))
            break
' "${DXVK_STAGE}/lib")"

if [[ -z "${DXVK_REAL_DYLIB}" || ! -f "${DXVK_REAL_DYLIB}" ]]; then
    echo "[ERR] libdxvk_d3d9 dylib not found in ${DXVK_STAGE}/lib" >&2
    exit 1
fi
install_name_tool -id "@rpath/libdxvk_d3d9.dylib" "${DXVK_REAL_DYLIB}"

# 4. Stage into the local install directory
echo ""
echo "=== [3/4] Staging into ${DEPS_MAC} ==="
mkdir -p "${DEPS_MAC}"
rm -rf "${DEPS_MAC}/zlib-ng" "${DEPS_MAC}/DirectXMath" "${DEPS_MAC}/dxvk"
mkdir -p "${DEPS_MAC}/DirectXMath"

cp -a "${ZLIB_STAGE}" "${DEPS_MAC}/zlib-ng"
cp -a "${DXMATH_SRC}/Inc" "${DEPS_MAC}/DirectXMath/Inc"
cp -a "${DXVK_STAGE}" "${DEPS_MAC}/dxvk"

if [[ ! -e "${DEPS_MAC}/dxvk/lib/libdxvk_d3d9.dylib" ]]; then
    ln -sf "$(basename "${DXVK_REAL_DYLIB}")" "${DEPS_MAC}/dxvk/lib/libdxvk_d3d9.dylib"
fi

# 5. Verify staged binaries & symbols
echo ""
echo "=== [4/4] Verifying the local install directory outputs ==="
file "${DEPS_MAC}/zlib-ng/lib/libz.a" "${DEPS_MAC}/dxvk/lib/libdxvk_d3d9.dylib"
otool -D "${DEPS_MAC}/dxvk/lib/libdxvk_d3d9.dylib"
otool -L "${DEPS_MAC}/dxvk/lib/libdxvk_d3d9.dylib"

echo "Exported D3D9 symbols:"
DXVK_SYMS="$(nm -gU "${DEPS_MAC}/dxvk/lib/libdxvk_d3d9.dylib" | grep -E ' _Direct3DCreate9$| _Direct3DCreate9Ex$' || true)"
echo "${DXVK_SYMS}"
if ! echo "${DXVK_SYMS}" | grep -q '_Direct3DCreate9$' || ! echo "${DXVK_SYMS}" | grep -q '_Direct3DCreate9Ex$'; then
    echo "[ERR] Missing required Direct3DCreate9 / Direct3DCreate9Ex exports in libdxvk_d3d9.dylib" >&2
    exit 1
fi

echo ""
echo "[OK] All macOS dependencies staged cleanly in ${DEPS_MAC}"
