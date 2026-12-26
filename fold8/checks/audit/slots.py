"""Exercise the Android picker, JVM streams, JNI import and CE writer on synthetic slots."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apk
from iv_save_test import fixture


def probe_source():
    # Temporary seam until slot I/O can be compiled independently of Activity.
    probe = Path(__file__).with_suffix(".kt").read_text(encoding="utf-8")
    code = (apk.MAIN / "java/com/gta4recomp/MainActivity.kt").read_text(encoding="utf-8")
    picker = code.index("    private fun launchExportSavePicker")
    picker_end = code.index("    @Suppress", picker)
    start = code.index("    private fun importSaveFromUri")
    end = code.index("    private fun applyIntentOverrides", start)
    constants = [line for line in code.splitlines()
                 if line.strip().startswith(("private const val REQ_EXPORT_SAVE ",
                                             "private external fun nativeImportSlot("))]
    return "\n".join([probe, *constants, code[picker:picker_end], code[start:end]])


def compile_import(tmp, home):
    """Keep the real JNI call and disk publication. Only the Activity and session are fakes."""
    bridge = (apk.MAIN / "cpp/jni_bridge.cpp").read_text()

    def function(signature):
        start = bridge.index(signature)
        return bridge[start:bridge.index("\n}", start) + 2]

    driver = r'''
#include <jni.h>
#include <memory>
#include <mutex>
#include <new>
#include <string>
#include "iv_slot.h"
#include "win32_common.h"
static int state;
static std::mutex g_slot_launch_mutex;
struct { bool active() const { return state == 1; } } g_session;
static bool OwnsActivity(JNIEnv *, jobject) { return state != 2; }
extern "C" JNIEXPORT void JNICALL
Java_com_gta4recomp_MainActivity_fakeState(JNIEnv *, jclass, jint value) { state = value; }
extern "C" JNIEXPORT void JNICALL
Java_com_gta4recomp_MainActivity_lastEpisode(JNIEnv *, jclass, jint value) {
    gta4_trilogy_set_episode(static_cast<gta4_episode_t>(value));
}
'''
    driver += function("std::string JStringToStd(") + "\n" + function("std::string JoinPath(")
    driver += '\nextern "C" ' + function("JNIEXPORT jstring JNICALL\nJava_com_gta4recomp_MainActivity_nativeImportSlot(")
    mac = sys.platform == "darwin"
    inc = home / "include"
    win = apk.ROOT / "runtime/win32"
    flags = ["-O1", "-fPIC", "-ffunction-sections", "-fdata-sections", "-fvisibility=hidden",
             "-DGTA4_LINK_RUNTIME=1", "-DGTA4_FOLD8_CE=1", "-I", win]
    obj = tmp / "writer.o"
    subprocess.run(["clang", *flags, "-c", win / "kernel32_shim.c", "-o", obj], check=True)
    shared = ["-dynamiclib", "-Wl,-dead_strip"] if mac else ["-shared", "-Wl,--gc-sections"]
    subprocess.run(["clang++", "-std=c++17", *shared, *flags, "-I", inc,
                    "-I", inc / ("darwin" if mac else "linux"), obj, "-x", "c++", "-",
                    "-o", tmp / "import-jni"], input=driver, text=True, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    jars = parser.add_mutually_exclusive_group(required=True)
    jars.add_argument("--cache", type=Path, help="Existing apk.py Kotlin jar directory (offline)")
    jars.add_argument("--fetch", action="store_true", help="Fetch pinned jars into temporary storage")
    args = parser.parse_args()
    if args.cache and not args.cache.is_dir():
        parser.error("Missing Kotlin cache")
    if sys.platform == "darwin":
        home = Path(subprocess.check_output(["/usr/libexec/java_home", "-v", "17"], text=True).strip())
    else:
        home = Path(shutil.which("javac") or parser.error("JDK 17 required")).resolve().parents[1]
    java = home / "bin/java"
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        cp, stdlib = apk.kotlin(args.cache or tmp / "kotlin", offline=not args.fetch)
        (tmp / "fixture").write_bytes(fixture())
        (tmp / "next").write_bytes(fixture(missions=2))
        (tmp / "episode").write_bytes(fixture("TLAD - Synthetic"))
        (tmp / "limit").write_bytes(fixture(size=16 << 20))
        compile_import(tmp, home)
        source = tmp / "Slots.kt"
        source.write_text(probe_source(), encoding="utf-8")
        classes = tmp / "classes"
        subprocess.run([java, "-cp", cp, "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler",
                        "-no-stdlib", "-no-reflect", "-jvm-target", "17", "-classpath", stdlib,
                        "-d", classes, source, apk.MAIN / "java/com/gta4recomp/FoldSlots.kt"], check=True)
        return subprocess.run([java, "-cp", f"{classes}{os.pathsep}{stdlib}",
                               "com.gta4recomp.MainActivity", tmp], timeout=30).returncode


if __name__ == "__main__":
    raise SystemExit(main())
