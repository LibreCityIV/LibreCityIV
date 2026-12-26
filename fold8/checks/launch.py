"""Offline JVM checks of the Fold8 app entry point and host checks of its private profile."""
import argparse
import os
from pathlib import Path
import platform
import re
import subprocess
import tempfile

import apk

HERE = Path(__file__).resolve().parent
KOTLIN = apk.MAIN / "java/com/gta4recomp"
PROFILE_PROBE = r'''
#define GTA4_FOLD8_CE 1
#define __ANDROID__ 1
#include "runtime/win32/offline_trilogy_shim.c"
#include <unistd.h>
int main(int argc, char **argv) {
    char dir[1300], id[16], guest[256], host[1500];
    if (argc != 2) return 1;
    gta4_win32_set_docs_dir("gta4_docs");
    /* A sign-in query must not recreate the app directory. Explicit creation still must. */
    gta4_win32_set_save_override_dir("private");
    if (rmdir("private") || rgsc_get_active_profile_id64(id) != 0xF0000001u ||
        strcmp(id, "F0000001") || !access("private", F_OK)) return 4;
    if (!gta4_win32_get_profile_save_dir(dir, sizeof(dir), id, sizeof(id), 1) ||
        access("private", F_OK)) return 5;
    gta4_win32_set_save_override_dir(NULL);
    if (setenv("GTA4_SAVE_DIR", "env", 1) || rgsc_get_active_profile_id64(id) != 0xF0000001u ||
        access("env", F_OK)) return 6;
    gta4_win32_set_save_override_dir(argv[1]);
    if (!gta4_win32_get_profile_save_dir(dir, sizeof(dir), id, sizeof(id), 1)) return 2;
    snprintf(guest, sizeof(guest), "C:\\Users\\Player\\Documents\\Rockstar Games\\GTA IV\\Profiles\\%s\\SGTA400", id);
    if (gta4_win32_resolve_path(guest, host, sizeof(host), 0)) return 3;
    puts(host);
    return 0;
}
'''


def verify_save_path(tmp):
    # Compare the Kotlin picker path with JNI and run the real Win32 path resolver.
    importer = (KOTLIN / "MainActivity.kt").read_text()
    if ("File(filesDir.canonicalFile, Fold8Ce.PROFILE)" not in importer or
            "nativeImportSlot(dir.absolutePath, bytes)" not in importer):
        raise SystemExit("Review the Android save path fixture against the updated importer")
    kotlin = (KOTLIN / "Fold8Ce.kt").read_text()
    profile = re.search(r'const val PROFILE = "([^"]+)"', kotlin)[1]
    cpp = (apk.MAIN / "cpp/jni_bridge.cpp").read_text()
    if (profile != "gta4_docs/Rockstar Games/GTA IV/Profiles/F0000001" or
            'JoinPath(profile, "SGTA400")' not in cpp or
            f'JoinPath(docs_dir, "{profile.split("/", 1)[1]}")' not in cpp or
            "gta4_win32_set_save_override_dir(save_dir.c_str())" not in cpp):
        raise SystemExit("Review the updated app-specific save path")
    exe = tmp / "lookup"
    subprocess.run(["clang", "-O1", "-Wl,-dead_strip", "-x", "c", "-",
                    "runtime/win32/kernel32_shim.c", "-o", exe], cwd=apk.ROOT, text=True,
                   input=PROFILE_PROBE, check=True)
    slot = tmp / profile / "SGTA400"
    slot.parent.mkdir(parents=True)
    slot.write_bytes(b"synthetic save")
    path = subprocess.check_output([exe, profile], cwd=tmp, env={"HOME": str(tmp)}, text=True)
    if tmp / path.strip() != slot or slot.read_bytes() != b"synthetic save":
        raise SystemExit("Private save not visible through profile resolver")
    print("PASS: private profile slot resolved at import path", flush=True)


def verify_window(tmp, chunks):
    flags = ["-std=c11", "-O1", "-Wl,-dead_strip"]
    if chunks:
        # Only the local temporary directory receives game-derived sources.
        names = ("L_00DB0A40", "L_00DB0E90", "L_010333D0", "L_012F7260")
        found = {}
        for path in chunks.glob("gta4_chunk_*.c"):
            src = path.read_text()
            for name in names:
                start = src.find(f"void {name}(")
                if start != -1:
                    if name in found:
                        raise SystemExit(f"Duplicate {name} in generated CE code")
                    found[name] = src[start:src.index("\n}", start) + 2]
        if set(found) != set(names):
            raise SystemExit(f"Missing generated CE functions: {sorted(set(names) - set(found))}")
        (tmp / "generated_window.h").write_text("\n".join(found[name] for name in names))
        flags.extend(["-DPROBE_CE_WINDOW", "-I", tmp])
    subprocess.run(["clang", *flags, HERE / "launch_window.c", "-o", tmp / "window"], check=True)
    subprocess.run([tmp / "window"], check=True, timeout=5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apk-dir", type=Path, required=True, help="Cached compiler directory from apk.py --out")
    parser.add_argument("--game-dir", type=Path, help="Optional verified IV directory, read only")
    parser.add_argument("--chunks", type=Path, help="Mac only: exercise trusted local lift.py CE output")
    parser.add_argument("--work", type=Path, required=True, help="Temporary build root outside the repository")
    args = parser.parse_args()
    if args.chunks and platform.system() != "Darwin":
        parser.error("--chunks requires macOS and Apple Clang")
    work = args.work.resolve()
    if work.is_relative_to(apk.ROOT) or (args.game_dir and work.is_relative_to(args.game_dir.resolve())):
        parser.error("Choose an independent external work directory")
    work.mkdir(parents=True, mode=0o700, exist_ok=True)
    cache = args.apk_dir.resolve() / "kotlin"
    if not cache.is_dir():
        parser.error("Missing compiler cache, run apk.py first")
    cp, stdlib = apk.kotlin(cache, offline=True)
    java = "java"
    if platform.system() == "Darwin":
        home = subprocess.check_output(["/usr/libexec/java_home", "-v", "17"], text=True).strip()
        java = Path(home) / "bin/java"
    with tempfile.TemporaryDirectory(dir=work) as folder:
        tmp = Path(folder)
        if platform.system() == "Darwin":
            verify_save_path(tmp)
            verify_window(tmp, None)
            if args.chunks:
                verify_window(tmp, args.chunks)
        classes = tmp / "classes"
        subprocess.run([java, "-Xmx1g", "-cp", cp, "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler",
                        "-no-stdlib", "-no-reflect", "-jvm-target", "17", "-classpath", stdlib,
                        "-d", classes, KOTLIN / "Fold8Ce.kt", KOTLIN / "FoldFrameRate.kt",
                        KOTLIN / "FoldBattery.kt", HERE / "launch.kt"], check=True)
        inputs = [args.game_dir.resolve()] if args.game_dir else []
        subprocess.run([java, "-cp", f"{classes}{os.pathsep}{stdlib}",
                        "com.gta4recomp.LaunchKt", tmp, *inputs], check=True)


if __name__ == "__main__":
    main()
