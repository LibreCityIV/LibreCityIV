"""Check the Fold8 dependency overlay using offline pinned sources and the Android NDK."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tools/android"))
import stage_adrenotools as overlay


def check(src, tmp, thread):
    dst = tmp / "staged"
    before = overlay.digest(src)
    overlay.stage(src, dst)
    modified = {n: (dst / n).stat().st_mtime_ns for n in overlay.FILES}
    overlay.stage(src, dst)
    if before != overlay.digest(src) or modified != {n: (dst / n).stat().st_mtime_ns for n in overlay.FILES}:
        raise RuntimeError("Input modified or unnecessary rebuild")
    alternate = tmp / "changed"
    for name in overlay.FILES:
        (alternate / name).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(src / name, alternate / name)
    (alternate / "src/driver.cpp").write_text("changed")
    for args in [(alternate, dst), (alternate, alternate), (src, alternate)]:
        try:
            overlay.stage(*args)
        except SystemExit:
            continue
        raise RuntimeError("Accepted modified sources or a non-private destination")

    # Run the actual functions against host stubs. No system libraries are opened.
    ns = dst / "lib/linkernsbypass"
    code = (ns / "android_linker_ns.cpp").read_text()
    start = code.index("void *linkernsbypass_namespace_dlopen_unique(")
    (tmp / "names.inc").write_text(code[start:code.index("\n}", start) + 2])
    code = (ns / "elf_soname_patcher.cpp").read_text()
    (tmp / "copy.inc").write_text(code[code.index("bool elf_soname_patch("):])
    flags = ["-fsanitize=thread"] if thread else ["-fsanitize=address,undefined"]
    subprocess.run(["clang++", "-std=c++20", "-O2", "-Wall", "-Wextra", "-Werror",
                    *flags, "-fno-sanitize-recover=all", "-I", tmp,
                    HERE / "adrenotools.cpp", "-o", tmp / "probe"], check=True)
    subprocess.run([tmp / "probe"], cwd=tmp, timeout=30, check=True)

    ndk = Path(os.environ["ANDROID_NDK_HOME"])
    build = tmp / "build"
    subprocess.run(["cmake", "-G", "Ninja", "-S", dst, "-B", build,
                    f"-DCMAKE_TOOLCHAIN_FILE={ndk}/build/cmake/android.toolchain.cmake",
                    "-DANDROID_ABI=arm64-v8a", "-DCMAKE_ANDROID_ARCH_ABI=arm64-v8a",
                    "-DANDROID_PLATFORM=android-29", "-DCMAKE_BUILD_TYPE=Release",
                    "-DCMAKE_CXX_STANDARD=20", "-DCMAKE_POSITION_INDEPENDENT_CODE=ON",
                    "-DCMAKE_CXX_FLAGS=-Werror", "-DCMAKE_C_FLAGS=-Werror"], check=True)
    subprocess.run(["cmake", "--build", build], check=True)
    print("PASS: Fold8 staging, drift rejection and NDK -Werror")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps", type=Path, required=True, help="android_deps.sh output")
    parser.add_argument("--thread", action="store_true", help="Run the host probe under TSan")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        check(args.deps / "libadrenotools", Path(work), args.thread)
