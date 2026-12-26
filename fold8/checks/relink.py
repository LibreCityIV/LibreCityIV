"""Exercise the APK CMake path with same-mtime replacements in a disposable build."""
import argparse
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import apk
from android import PREFIXES, require


def check(root, deps, ndk, thinlto):
    tools = ndk / "toolchains/llvm/prebuilt" / (platform.system().lower() + "-x86_64") / "bin"
    build = root / "android"
    local = root / "deps"
    local.mkdir()
    for folder in PREFIXES.values():
        if folder == "sdl2":
            shutil.copytree(deps / folder, local / folder)
        else:
            (local / folder).symlink_to(deps / folder, target_is_directory=True)
    args = SimpleNamespace(archive=None, fixture=True, pgo=("OFF", "", ""), deps=local, thinlto=thinlto)
    apk.native(args, ndk, tools, build)
    linked = build / "libgta4recomp.so"
    lib = local / "sdl2/lib/libSDL2.so"
    staged = build / lib.name
    archive = build / "empty.a"
    original = apk.sha(linked)

    if thinlto:
        # Comparing only stripped code misses changes to local .llvm.*
        # names that alter the ELF build ID and hence the signed APK.
        clone = root / "second-checkout"
        for folder in ("runtime", "android/app/src/main/cpp"):
            shutil.copytree(apk.ROOT / folder, clone / folder)
        for name in ("cmake/Runtime.cmake", "tools/android/stage_adrenotools.py",
                     "tools/android/fold8-adrenotools.patch"):
            (clone / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(apk.ROOT / name, clone / name)
        repeat = root / "repeat/android"
        with patch.object(apk, "MAIN", clone / "android/app/src/main"):
            apk.native(args, ndk, tools, repeat)
        require(apk.sha(repeat / linked.name) == original, "Checkout path changed the ThinLTO ELF")
        print("PASS: identical unstripped JNI library across two source and build roots")

    def rebuild(changed):
        before = linked.stat().st_mtime_ns
        apk.run("cmake", "-S", apk.MAIN / "cpp", "-B", build)
        apk.run("cmake", "--build", build, "--target", "gta4recomp", "--parallel", "5")
        require((before != linked.stat().st_mtime_ns) == changed, f"Expected relink={changed}")
        require(apk.sha(staged) == apk.sha(lib), "Stale shared library")

    def replace(target, contents):
        stamp = target.stat()
        target.write_bytes(contents)
        os.utime(target, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        rebuild(True)

    rebuild(False)
    # Trailing bytes preserve the input ELF's loadable segments.
    saved = lib.read_bytes()
    replace(lib, saved + b"test")
    replace(lib, saved)
    staged.unlink()
    rebuild(False)

    obj = root / "one.o"
    subprocess.run([tools / "aarch64-linux-android29-clang", "-fPIC", "-fvisibility=hidden",
                    "-I", apk.ROOT / "runtime/core", "-x", "c", "-c", "-", "-o", obj],
                   input=b"""#include "dispatch.h"
static void one(CPU *cpu) { cpu->eax = 1; }
const gta4_func_entry_t g_gta4_lifted_funcs[] = {{1, one}};
const uint32_t g_gta4_lifted_count = 1;
""", check=True)
    alt = root / "one.a"
    apk.run(tools / "llvm-ar", "rcsD", alt, obj)
    saved = archive.read_bytes()
    replace(archive, alt.read_bytes())
    require(apk.sha(linked) != original, "Changed dispatch table missing from the ELF")
    replace(archive, saved)
    require(apk.sha(linked) == original, "Restored ELF differs from the clean build")
    rebuild(False)
    print(f"PASS: same-mtime shared library and archive, missing stage, no-op, ThinLTO={thinlto}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--deps", type=Path, required=True)
    cli.add_argument("--no-thinlto", action="store_true")
    args = cli.parse_args()
    with tempfile.TemporaryDirectory(prefix="fold8-relink-") as tmp:
        check(Path(tmp).resolve(), args.deps.resolve(), Path(os.environ["ANDROID_NDK_HOME"]).resolve(),
              not args.no_thinlto)
