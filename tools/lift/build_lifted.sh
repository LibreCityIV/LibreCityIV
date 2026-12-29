#!/usr/bin/env bash
# tools/lift/build_lifted.sh
#
# Full GTAIV.exe (.text RVA 0x00001000..0x00A72EFA) static lift + dual-arch
# parallel Clang compilation into:
#   - build/lifted/libgta4_lifted_x64.a          (host x86_64, no ThinLTO)
#   - build/android_arm64/libgta4_lifted_arm64.a (arm64-v8a cortex-x3 ThinLTO + NDK llvm-ar)
set -euo pipefail
export SOURCE_DATE_EPOCH=946684800 ZERO_AR_DATE=1 LC_ALL=C
unset CPATH C_INCLUDE_PATH CPLUS_INCLUDE_PATH CCC_OVERRIDE_OPTIONS DEPENDENCIES_OUTPUT COMPILER_PATH

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

PYTHON_BIN="${GTA4_PYTHON:-python3}"
PCRECOMP=""
CHUNKS_DIR="$REPO_ROOT/generated/chunks"

X64_CLANG="${GTA4_X64_CLANG:-clang}"
if command -v llvm-ar-18 >/dev/null 2>&1; then
    X64_AR="${GTA4_X64_AR:-llvm-ar-18}"
    X64_LTO_FLAG="-flto=thin"
elif command -v llvm-ar >/dev/null 2>&1; then
    X64_AR="${GTA4_X64_AR:-llvm-ar}"
    X64_LTO_FLAG="-flto=thin"
else
    X64_AR="${GTA4_X64_AR:-ar}"
    X64_LTO_FLAG=""
fi
X64_BUILD_DIR="$REPO_ROOT/build/lifted"
X64_OBJ_DIR="$X64_BUILD_DIR/objects"
X64_ARCHIVE="$X64_BUILD_DIR/libgta4_lifted_x64.a"

NDK_BIN="/opt/android-ndk/current/toolchains/llvm/prebuilt/linux-x86_64/bin"
ARM64_CLANG="${GTA4_ARM64_CLANG:-$NDK_BIN/aarch64-linux-android29-clang}"
ARM64_AR="${GTA4_ARM64_AR:-$NDK_BIN/llvm-ar}"
ARM64_BUILD_DIR="$REPO_ROOT/build/android_arm64"
ARM64_OBJ_DIR="$ARM64_BUILD_DIR/objects"
ARM64_ARCHIVE="$ARM64_BUILD_DIR/libgta4_lifted_arm64.a"

NUM_CHUNKS="${GTA4_NUM_CHUNKS:-256}"
JOBS="${GTA4_JOBS:-16}"
SKIP_RELIFT="${GTA4_SKIP_RELIFT:-0}"
BUILD_TARGET="${GTA4_ARCH:-both}"
REGISTER_MODE=""

while (( $# )); do
    arg="$1"
    shift
    case "$arg" in
        --skip-relift) SKIP_RELIFT=1 ;;
        --pcrecomp) PCRECOMP="${1:?Expected the pinned pcrecomp root}"; shift ;;
        --pcrecomp=*) PCRECOMP="${arg#*=}" ;;
        --promote-registers|--promote-registers=precise|--promote-registers=precise-ordered|--ordered-sse)
            if [[ -n "$REGISTER_MODE" ]]; then echo "Choose one lowering mode." >&2; exit 2; fi
            REGISTER_MODE="$arg" ;;
        --x64-only)    BUILD_TARGET=x64 ;;
        --arm64-only)  BUILD_TARGET=arm64 ;;
        *) echo "Unknown arg: $arg" >&2; exit 2 ;;
    esac
done

if [[ ! "$BUILD_TARGET" =~ ^(x64|arm64|both)$ || ! "$NUM_CHUNKS" =~ ^[1-9][0-9]*$ || ! "$JOBS" =~ ^[1-9][0-9]*$ ]]; then
    echo "Invalid GTA4_ARCH, GTA4_NUM_CHUNKS or GTA4_JOBS" >&2
    exit 2
fi

if [[ "$SKIP_RELIFT" == "1" ]]; then
    echo "[1/5] GTA4_SKIP_RELIFT=1: reusing existing C chunks in $CHUNKS_DIR..."
else
    : "${PCRECOMP:?Use --pcrecomp with the pinned pcrecomp root}"
    PE_PATH="${GTA4_PE_PATH:?Set GTA4_PE_PATH to the local game executable}"
    echo "[1/5] Exporting fresh CFG/RTTI and lifting GTAIV.exe into $NUM_CHUNKS weighted C chunks..."
    (
        cfg="$(mktemp -d "${TMPDIR:-/tmp}/gta4-cfg.XXXXXX")"
        trap 'rm -rf -- "$cfg"' EXIT
        export PYTHONPYCACHEPREFIX="$cfg/pycache"
        "$PYTHON_BIN" -B "$SCRIPT_DIR/export_gta4_cfg.py" --pe "$PE_PATH" --out-dir "$cfg"
        "$PYTHON_BIN" -B "$SCRIPT_DIR/gta4_lift.py" \
            --pcrecomp "$PCRECOMP" \
            --pe "$PE_PATH" \
            --funcs "$cfg/GTAIV_funcs.txt" \
            --cfg "$cfg/GTAIV_cfg.json" \
            --rtti-seeds "$cfg/rtti_seeds.json" \
            --out-dir "$CHUNKS_DIR" \
            --num-chunks "$NUM_CHUNKS" ${REGISTER_MODE:+"$REGISTER_MODE"}
    )
fi

echo "[2/5] Verifying RECOMP_TODO count across generated/chunks/..."
"$PYTHON_BIN" -B - "$SCRIPT_DIR" "$CHUNKS_DIR" "$NUM_CHUNKS" "$REGISTER_MODE" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from lift_inputs import chunk_header, lowering

folder, count, option = Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
registers = (option.partition("=")[2] or "on") if option.startswith("--promote-registers") else None
header = (chunk_header(**lowering(registers, option == "--ordered-sse")) + "\n").encode()
names = {f"gta4_chunk_{i:03}.c" for i in range(count)}
if {p.name for p in folder.glob("gta4_chunk_*.c")} != names:
    sys.exit("Incomplete or stale chunk set; omit --skip-relift.")
for name in sorted(names | {"gta4_lifted_table.c", "gta4_lifted_decls.h"}):
    data = (folder / name).read_bytes()
    if not data or b"RECOMP_TODO(" in data or b"experimental-fp:" in data or (name in names and not data.startswith(header)):
        sys.exit(f"Unfinished or incompatible translation: {name}")
PY
sources=("$CHUNKS_DIR"/gta4_chunk_*.c "$CHUNKS_DIR/gta4_lifted_table.c")

input_hash() {
    sha256sum "$@" | sha256sum | awk '{print $1}'
}

compile_and_archive() {
    local label="$1"
    local clang_bin="$2"
    local ar_bin="$3"
    local obj_dir="$4"
    local out_dir="$5"
    local archive_path="$6"
    local extra_flags="$7"

    mkdir -p "$obj_dir" "$out_dir"

    local global_hash compiler common_hash source_hash
    compiler="$(command -v "$clang_bin")"
    local -a common=("$compiler" "$SCRIPT_DIR/build_lifted.sh" "$SCRIPT_DIR/lift_inputs.py"
                     "$CHUNKS_DIR/gta4_lifted_decls.h" "$REPO_ROOT/runtime/core/"*.h)
    if [[ "$compiler" == */*-clang && -f "${compiler%/*}/clang" ]]; then
        common+=("${compiler%/*}/clang")
    fi
    source_hash="$(input_hash "${sources[@]}")"
    common_hash="$(input_hash "${common[@]}")"
    global_hash="$(printf '%s\n%s\n' "$extra_flags" "$common_hash" | sha256sum | awk '{print $1}')"

    echo "[$label] Incremental compile ($JOBS jobs, cache=$obj_dir)..."

    export GTA4_C_BIN="$clang_bin"
    export GTA4_I_DIR="$REPO_ROOT/runtime/core"
    export GTA4_C_INC="$CHUNKS_DIR"
    export GTA4_O_DIR="$obj_dir"
    export GTA4_FLAGS="$extra_flags"
    export GTA4_GLOBAL_HASH="$global_hash"

    local recompiled_log="$obj_dir/.recompiled_list"
    : > "$recompiled_log"
    export GTA4_RECOMPILED_LOG="$recompiled_log"

    printf '%s\0' "${sources[@]}" | \
        xargs -0 -P "$JOBS" -I {} bash -c '
            set -euo pipefail
            src="$1"
            base="$(basename "$src" .c)"
            obj="$GTA4_O_DIR/$base.o"
            hfile="$GTA4_O_DIR/$base.hash"
            cur_hash="$( { printf "%s\n" "$GTA4_GLOBAL_HASH"; cat "$src"; } | sha256sum | awk "{print \$1}" )"
            if [[ -s "$obj" && -f "$hfile" ]] && [[ "$(< "$hfile")" == "$cur_hash $(sha256sum < "$obj")" ]]; then
                exit 0
            fi
            tmp="$(mktemp -d "$GTA4_O_DIR/.compile.XXXXXX")"
            trap "rm -rf -- \"\$tmp\"" EXIT
            "$GTA4_C_BIN" $GTA4_FLAGS \
                -I"$GTA4_I_DIR" -I"$GTA4_C_INC" \
                -Wno-unused-label \
                -Wno-unused-variable \
                -Wno-parentheses-equality \
                -c "$src" -o "$tmp/object"
            test -s "$tmp/object"
            checksum="$(sha256sum < "$tmp/object")"
            printf "%s %s\n" "$cur_hash" "$checksum" > "$tmp/hash"
            mv -f "$tmp/object" "$obj"
            mv -f "$tmp/hash" "$hfile"
            printf "%s\n" "$base" >> "$GTA4_RECOMPILED_LOG"
        ' _ {}

    local src base obj_count recompiled_count
    local -a objects=()
    for src in "${sources[@]}"; do
        base="${src##*/}"
        objects+=("$obj_dir/${base%.c}.o")
    done
    obj_count="${#objects[@]}"
    recompiled_count="$(wc -l < "$recompiled_log")"
    echo "      Compiled $recompiled_count/$obj_count objects ($((obj_count - recompiled_count)) cached)."

    # A previous run may have compiled every object and failed in ar. Always
    # repack the requested set in a fresh file before replacing a good archive.
    echo "[$label] Archiving into $archive_path via $ar_bin..."
    (
        tmp="$(mktemp -d "$out_dir/.archive.XXXXXX")"
        trap 'rm -rf -- "$tmp"' EXIT
        "$ar_bin" rcs "$tmp/archive.a" "${objects[@]}"
        test -s "$tmp/archive.a"
        if [[ "$(input_hash "${sources[@]}")" != "$source_hash" || "$(input_hash "${common[@]}")" != "$common_hash" ]]; then
            echo "Build inputs changed during compilation." >&2
            exit 1
        fi
        mv -f "$tmp/archive.a" "$archive_path"
    )
    local sz
    sz="$(wc -c < "$archive_path")"
    echo "[OK] Built $archive_path ($sz bytes, $obj_count objects)"
}

if [[ "$BUILD_TARGET" == "both" || "$BUILD_TARGET" == "x64" ]]; then
    compile_and_archive "3/5 x86_64" \
        "$X64_CLANG" "$X64_AR" "$X64_OBJ_DIR" "$X64_BUILD_DIR" "$X64_ARCHIVE" \
        "-O3 -std=c11 -march=x86-64-v3 -fomit-frame-pointer -fno-math-errno -fno-trapping-math -fPIC -ffunction-sections -fdata-sections -fstrict-aliasing ${X64_LTO_FLAG}"
fi

if [[ "$BUILD_TARGET" == "both" || "$BUILD_TARGET" == "arm64" ]]; then
    compile_and_archive "4/5 arm64-v8a" \
        "$ARM64_CLANG" "$ARM64_AR" "$ARM64_OBJ_DIR" "$ARM64_BUILD_DIR" "$ARM64_ARCHIVE" \
        "-O3 -std=c11 -march=armv8.5-a+crypto+fp16+dotprod+rcpc+i8mm+bf16 -mtune=cortex-x3 -fomit-frame-pointer -fno-math-errno -fno-trapping-math -fPIC -fvisibility=hidden -ffunction-sections -fdata-sections -flto=thin -fstrict-aliasing"
fi

echo "[5/5] Lifted build complete (RECOMP_TODO=0)."
