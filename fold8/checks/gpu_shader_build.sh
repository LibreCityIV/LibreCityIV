#!/usr/bin/env bash
# Build the existing DXVK shader tools for the Mac, with the same pins as android_deps.sh.
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")" && pwd -P)"
dest="${1:?Usage: bash fold8/checks/gpu_shader_build.sh NEW_DIRECTORY}"
if [[ $# -ne 1 ]]; then
    echo "expected NEW_DIRECTORY" >&2
    exit 2
fi
# Make the output private, fresh and outside the clone.
dest="$(python3 -B - "$here" "$dest" <<'PY'
from pathlib import Path
import sys
path = Path(sys.argv[2]).resolve()
if path.is_relative_to(Path(sys.argv[1]).parents[1]):
    raise SystemExit("Use a new private directory outside the clone")
path.mkdir(mode=0o700)
print(path)
PY
)"
cd "$dest"
while read -r name sha url; do
    case "$name" in
      dxvk/subprojects/dxbc-spirv) dir=src ;;
      dxvk/subprojects/dxbc-spirv/submodules/spirv_headers) dir=src/submodules/spirv_headers ;;
      *) continue ;;
    esac
    if [[ -n "${ANDROID_SOURCE_CACHE:-}" ]]; then
        cp "$ANDROID_SOURCE_CACHE/$sha" "$sha"
    else
        curl -fsSL --retry 2 --connect-timeout 15 --max-time 120 "$url" -o "$sha"
    fi
    printf '%s  %s\n' "$sha" "$sha" | shasum -a 256 -c -
    mkdir -p "$dir"
    tar -xf "$sha" -C "$dir" --strip-components=1
done < "$here/android_sources.txt"
cd src
# Relative paths also work if the chosen temp directory contains spaces.
printf '%s\n' {dxbc,sm3,ir,ir/passes,spirv,util}/*.cpp |
    xargs -P 2 -n 1 clang++ -DDXBC_SPV_ENABLE_SM5 -DDXBC_SPV_ENABLE_SM3 \
    -DDXBC_SPV_ENABLE_SPIRV -std=c++17 -fno-exceptions -c
for name in dxbc_compiler dxbc_disasm; do
    clang++ -DDXBC_SPV_ENABLE_SM5 -DDXBC_SPV_ENABLE_SM3 -DDXBC_SPV_ENABLE_SPIRV \
        -std=c++17 -fno-exceptions "tools/$name.cpp" ./*.o -o "$dest/$name"
done
