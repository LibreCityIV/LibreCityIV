"""Build the common payload once on the release Mac. No PC game input needed."""
import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "fold8/checks"))
import apk
import lift
import native_inputs
from android import require
from native_inputs import sha


def link_plan(build, placeholder, dest):
    """Use Ninja's actual inputs, including hooks. Never link the placeholder."""
    def ninja(*args):
        return subprocess.check_output(["ninja", "-C", build, "-t", *args], text=True)
    lib = "libgta4recomp.so"
    lines = ninja("commands", "gta4recomp").splitlines()
    line, = [line for line in lines if f" -o {lib} " in line]
    argv = shlex.split(line.split(" && ")[1])
    require(Path(argv[0]).name == "clang++" and argv[1] == "--target=aarch64-none-linux-android29"
            and argv[2].startswith("--sysroot="), "Unexpected Android link command")
    targets = [row.strip().lstrip("| ") for row in ninja("query", lib).splitlines()
               if row.endswith((".a", ".o", ".so")) and not row.startswith(lib)]
    apk.run("ninja", "-C", build, "-j5", *sorted({t for t in targets if not Path(t).is_absolute()}))
    (dest / "link").mkdir()
    result = []
    for arg in argv[3:]:
        if arg.endswith(".a") and (build / arg).resolve() == placeholder.resolve():
            result.append("{archive}")
        elif arg == lib:
            result.append("{output}")
        elif arg.endswith((".o", ".so", ".a")) and not arg.startswith("-"):
            path = build / arg
            require(arg in targets and path.is_file(), f"Missing link input: {arg}")
            target = dest / "link" / path.name
            require(not target.exists(), f"Ambiguous input {path.name}")
            shutil.copyfile(path, target)
            result.append("link/" + target.name)
        else:
            require(arg.startswith("-") and not any(c in arg for c in "/\\@"), f"Host flag: {arg}")
            result.append(arg)
    require(result.count("{archive}") == result.count("{output}") == 1, "Invalid link template")
    return result


def shared(args, build, tools, dest):
    hooks = build / "libadrenotools/src/hook"
    libraries = [args.deps / n for n in native_inputs.SHARED]
    libraries += [tools.parent / "sysroot/usr/lib/aarch64-linux-android/libc++_shared.so"]
    libraries += [hooks / f"lib{n}.so" for n in ("main_hook", "hook_impl", "gsl_alloc_hook", "file_redirect_hook")]
    (dest / "libs").mkdir()
    require(sha(args.turnip) == apk.TURNIP_SHA256, "Wrong Turnip binary")
    for path in [*libraries, args.turnip]:
        if path == args.turnip:
            target = dest / "libs" / apk.TURNIP_SO
            shutil.copyfile(path, target)
            require(sha(target) == apk.TURNIP_SHA256, "Turnip changed while copying")
        else:
            target = dest / "libs" / path.name
            apk.run(tools / "llvm-strip", "--strip-unneeded", "-o", target, path)
        elf = subprocess.check_output([tools / "llvm-readelf", "-hlW", target], text=True)
        align = [int(l.split()[-1], 16) for l in elf.splitlines() if l.strip().startswith("LOAD ")]
        require("AArch64" in elf and align and min(align) >= 16384, path.name)
    native_inputs.verify_dxvk((dest / "libs/libdxvk_d3d9.so").read_bytes(), "game")


def prepare(opts, work, dest):
    ndk, sdk = (Path(os.environ[name]).resolve() for name in ("ANDROID_NDK_HOME", "ANDROID_HOME"))
    tools, bt = ndk / "toolchains/llvm/prebuilt/darwin-x86_64/bin", sdk / "build-tools/35.0.0"
    build = work / "native"
    placeholder = work / "private.a"
    apk.run(tools / "llvm-ar", "rcsD", placeholder)
    args = apk.parse_args(["--out", str(work), "--archive", str(placeholder),
                           "--deps", str(opts.deps.resolve()), "--turnip", str(opts.turnip)])
    args.thinlto, args.pgo, args.app_id = True, ("OFF", "", ""), apk.BUILDER_ID
    before = native_inputs.checked(args.deps, "game")
    require("28.2.13676358" in (ndk / "source.properties").read_text(), "Expected NDK r28c")
    apk.configure_native(args, ndk, tools, build, placeholder)
    link = link_plan(build, placeholder, dest)
    shared(args, build, tools, dest)
    if opts.kotlin:
        (work / "kotlin").mkdir()
        for jar in opts.kotlin.glob("*.jar"):
            shutil.copyfile(jar, work / "kotlin" / jar.name)
        args.offline = True
    dex = apk.frontend(args, work, sdk, bt, release_code=opts.version)
    apk.run(bt / "zipalign", "4", work / "base.apk", dest / "base.apk")
    shutil.copyfile(dex, dest / "classes.dex")
    require(native_inputs.checked(args.deps, "game") == before, "Native inputs changed")
    files = list(lift.SOURCES) + [
        "fold8/checks/assets.py", "fold8/evidence/layout.txt", "fold8/evidence/assets.json",
        "android/app/src/main/java/com/gta4recomp/Fold8Ce.kt", "android/app/src/main/cpp/jni_bridge.cpp"]
    files += [str(p.relative_to(ROOT)) for p in (ROOT / "runtime/core").glob("*.h")]
    for rel in files:
        target = dest / "source" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, target)
    cpu = dest / "pcrecomp/tools/lift/lift32_cpu.py"
    cpu.parent.mkdir(parents=True)
    shutil.copyfile(opts.pcrecomp / "tools/lift/lift32_cpu.py", cpu)
    require(sha(cpu) == lift.PCRECOMP_SHA256, "Unexpected pcrecomp version")
    files = {f.relative_to(dest).as_posix(): sha(f) for f in sorted(dest.rglob("*")) if f.is_file()}
    manifest = dict(schema=1, app=apk.BUILDER_ID, version=opts.version, link=link, files=files)
    (dest / "kit.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dest", "deps", "turnip", "pcrecomp", "kotlin"):
        parser.add_argument("--" + name, type=Path, required=name != "kotlin")
    parser.add_argument("--version", type=int, required=True)
    opts = parser.parse_args()
    dest = opts.dest.resolve()
    require(not dest.is_relative_to(ROOT) and not dest.exists(), "Use a new directory outside Git")
    os.umask(0o077)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as stage:
        work = Path(stage).resolve()
        payload = work / "kit"
        payload.mkdir()
        prepare(opts, work, payload)
        payload.rename(dest)
    print("Kit:", sha(dest / "kit.json"))


if __name__ == "__main__":
    main()
