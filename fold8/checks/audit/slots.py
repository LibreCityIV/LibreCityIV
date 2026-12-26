"""Run the current Android import/export methods on synthetic JVM streams only."""
import argparse
import os
from pathlib import Path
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
                 if line.strip().startswith(("private const val MAX_SAVE_BYTES ",
                                             "private const val REQ_EXPORT_SAVE "))]
    return "\n".join([probe, *constants, code[picker:picker_end], code[start:end]])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    jars = parser.add_mutually_exclusive_group(required=True)
    jars.add_argument("--cache", type=Path, help="Existing apk.py Kotlin jar directory (offline)")
    jars.add_argument("--fetch", action="store_true", help="Fetch pinned jars into temporary storage")
    args = parser.parse_args()
    if args.cache and not args.cache.is_dir():
        parser.error("Missing Kotlin cache")
    java = "java"
    if sys.platform == "darwin":
        home = subprocess.check_output(["/usr/libexec/java_home", "-v", "17"], text=True).strip()
        java = Path(home) / "bin/java"
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        cp, stdlib = apk.kotlin(args.cache or tmp / "kotlin", offline=not args.fetch)
        (tmp / "fixture").write_bytes(fixture())
        source = tmp / "Slots.kt"
        source.write_text(probe_source(), encoding="utf-8")
        classes = tmp / "classes"
        subprocess.run([java, "-cp", cp, "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler",
                        "-no-stdlib", "-no-reflect", "-jvm-target", "17", "-classpath", stdlib,
                        "-d", classes, source, apk.MAIN / "java/com/gta4recomp/FoldSlots.kt"], check=True)
        return subprocess.run([java, "-cp", f"{classes}{os.pathsep}{stdlib}",
                               "com.gta4recomp.SlotsKt", tmp]).returncode


if __name__ == "__main__":
    raise SystemExit(main())
