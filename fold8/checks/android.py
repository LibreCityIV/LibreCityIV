"""Cross-link the Android runtime with a synthetic empty dispatch table. Never run it."""
import argparse
from collections import defaultdict
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CONTROLS = ("8ed9763af4dce0c714d3120dce57c9a3c83e97f8",
            "e5e53dec5d92afdb71127cd19687c65622f50520",
            "3e46c4a8f2811b466b0b70d0c5e1e2a6e127050f")
PREFIXES = {"DXVK": "dxvk", "SDL2": "sdl2", "OPENAL": "openal-soft",
            "FFMPEG": "ffmpeg", "ZLIB_NG": "zlib-ng", "DIRECTXMATH": "DirectXMath",
            "ADRENOTOOLS": "libadrenotools"}
CORE = {"mem.c.o", "dispatch.c.o", "pe_loader.c.o", "tls_seh.c.o"}
REGISTRARS = {
    "kernel32_shim.c.o": ("kernel32_shims",),
    "user32_gdi32_shim.c.o": ("user32_gdi32_shims",),
    "misc_win32_shim.c.o": ("advapi32_shell32_winmm_ole32_shims", "misc_win32_shims", "vcomp_shims"),
    "crypt_wintrust_ws2_shim.c.o": ("crypt32_wintrust_shims", "ws2_32_shims"),
    "d3d9_shim.c.o": ("d3d9_shims",),
    "dinput8_xinput_shim.c.o": ("dinput8_shims",),
    "dsound_openal_shim.c.o": ("dsound_shims",),
    "binkw32_ffmpeg_shim.c.o": ("media_shims",),
    "offline_trilogy_shim.c.o": ("steam_rgsc_shims",),
    "crt_overrides.c.o": ("native_overrides",),
    "rage_fixes.cpp.o": ("rage_fixes",),
}
HOOKS = ("gta4_user32_set_window_hooks", "gta4_d3d9_set_window_hooks",
         "gta4_d3d9_set_rage_fix_hooks", "gta4_d3d9_set_sched_hooks",
         "gta4_audio_register_event_hook", "gta4_audio_register_event_query_hook",
         "gta4_media_register_vfs_hook", "gta4_ole32_register_com_factory")


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def output(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True)


def check_registration(objects, archive_nm, full, elf_nm="", registry_asm=""):
    # Inspect each member before ThinLTO can inline the registrars. A weak
    # reference, a replacement from a test object or an empty glue object
    # can otherwise satisfy the shared library's --no-undefined check.
    symbols = defaultdict(list)
    for member, kind, name in re.findall(
            r"^.*:([^:\n]+\.o):\s+(?:[-\da-fA-F]+\s+)?(\w)\s+(\w+)$", archive_nm, re.M):
        symbols[name].append((member, kind))

    def definition(name, member):
        defs = [(obj, typ) for obj, typ in symbols[name] if typ != "U"]
        require(defs == [(member, "T")], f"Expected a single strong {name} in {member}, got {defs}")

    def implementation(name):
        # AArch64 ret and mov/ret stubs occupy at most eight bytes.
        matches = re.findall(rf"^[0-9a-f]+ ([0-9a-f]+) (\w) {name}$", elf_nm, re.M)
        require(len(matches) == 1 and matches[0][1] in ("t", "T") and int(matches[0][0], 16) > 8,
                f"Missing or empty {name} in final ELF")

    require(CORE <= set(objects) and "runtime_glue.c.o" not in objects, "Unexpected core objects")
    definition("gta4_dispatch_init", "dispatch.c.o")
    external = {name for name, refs in symbols.items()
                if name.startswith(("gta4_", "__llvm_profile_"))
                and any(obj in CORE and typ in ("U", "w") for obj, typ in refs)
                and not any(obj in CORE and typ == "T" for obj, typ in refs)}
    require(not external, f"Core depends on {sorted(external)}")
    for name in ("gta4_register_native_overrides", "gta4_crt_native_memmove", "gta4_crt_native_memset"):
        definition(name, "crt_overrides.c.o")
    require(("crt_overrides.c.o", "U") in symbols["gta4_dispatch_register_override"],
            "Missing native override registrations")

    register, wire = "gta4_register_all_shims", "gta4_wire_subsystem_hooks"
    if not full:
        require(not {"registry.c.o", "wiring.c.o", "training.c.o"}.intersection(objects)
                and not symbols[register] and not symbols[wire], "Full registration in isolated probe")
        implementation("gta4_crt_native_memmove")
        implementation("gta4_crt_native_memset")
        return
    definition(register, "registry.c.o")
    definition(wire, "wiring.c.o")
    require([obj for obj, typ in symbols[wire] if typ == "U"] == ["registry.c.o"],
            "Only registry.c may invoke subsystem wiring")
    for member, registrars in REGISTRARS.items():
        for registrar in registrars:
            name = "gta4_register_" + registrar
            definition(name, member)
            require(("registry.c.o", "U") in symbols[name], f"Missing registration of {name}")
    for name in HOOKS:
        require(("wiring.c.o", "U") in symbols[name], f"Missing wiring for {name}")
    for action in ("begin", "finish", "cancel", "flush_profile"):
        definition("gta4_pgo_" + action, "training.c.o")
    # --undefined alone could retain only a weak symbol or a return stub.
    implementation(register)
    implementation(wire)
    calls = re.findall(rf"\bbl?\s+\S+\s+<{wire}>", registry_asm)
    require(len(calls) == 1, f"Expected one call to {wire} from {register}, got {len(calls)}")


def inspect(source, build, tools, full):
    library = build / ("android/libgta4recomp.so" if full else "libfold8check.so")
    header = output(tools / "llvm-readelf", "-h", library)
    require("AArch64" in header and "ELF64" in header and "DYN" in header, "Unexpected ELF")
    exports = output(tools / "llvm-nm", "-D", "--defined-only", library)
    names = {line.split()[-1] for line in exports.splitlines()}
    archive = build / "android/libgta4_runtime.a"
    objects = output(tools / "llvm-ar", "t", archive).splitlines()
    result = f"AArch64, {len(objects)} runtime objects"
    if source == ROOT or (source / "cmake/Runtime.cmake").is_file():
        archive_nm = output(tools / "llvm-nm", "-A", "-g", archive)
        elf_nm = output(tools / "llvm-nm", "-S", "--defined-only", library)
        registry_asm = ""
        if full:
            registry_asm = output(tools / "llvm-objdump", "--no-show-raw-insn",
                                  "--disassemble-symbols=gta4_register_all_shims", library)
        check_registration(objects, archive_nm, full, elf_nm, registry_asm)
        result += ", core isolated" + (", strong wiring" if full else "")
    if not full:
        require("force_link" in names, "Registration probe missing")
        return result + ", registration linked"
    main = source / "android/app/src/main/java/com/gta4recomp/MainActivity.kt"
    jni = re.findall(r"external fun (native\w+)\(", main.read_text())
    cmake = (source / "android/app/src/main/cpp/CMakeLists.txt").read_text()
    hooks = re.findall(r"--export-dynamic-symbol=(gta4_android_\w+)", cmake)
    expected = {"Java_com_gta4recomp_MainActivity_" + method for method in jni}
    expected.update(["JNI_OnLoad", *hooks])
    require(jni and hooks and expected <= names, f"Missing JNI/DXVK exports: {sorted(expected - names)}")
    dynamic = output(tools / "llvm-readelf", "-d", library)
    for dep in ("libdxvk_d3d9.so", "libSDL2.so", "libopenal.so"):
        require(f"[{dep}]" in dynamic, f"Missing DT_NEEDED {dep}")
    return result + f", JNI_OnLoad + {len(jni)} JNI methods, {len(hooks)} hooks"


def run_check(tmp, rev, ndk, tools, deps, logs):
    name = rev[:7]
    source = ROOT
    if rev != "work":
        source = tmp / f"source-{name}"
        source.mkdir()
        archive = tmp / "control.tar"
        subprocess.run(["git", "archive", "-o", archive, rev, "runtime", "android/app/src/main"],
                       cwd=ROOT, check=True)
        subprocess.run(["tar", "-xf", archive, "-C", source], check=True)

    build = tmp / f"build-{name}"
    configure = ["cmake", "-S", HERE / "android", "-B", build, "-G", "Ninja",
                 f"-DCMAKE_TOOLCHAIN_FILE={ndk}/build/cmake/android.toolchain.cmake",
                 "-DANDROID_ABI=arm64-v8a", "-DANDROID_PLATFORM=android-29",
                 "-DANDROID_STL=c++_shared", "-DCMAKE_BUILD_TYPE=Release",
                 f"-DSOURCE={source}", f"-DBACKENDS={'ON' if deps else 'OFF'}"]
    if deps:
        paths = {key: deps / name for key, name in PREFIXES.items()}
        # This link-only probe intentionally builds the non-CE entry point.
        # Exercise the same pinned dependency as apk.py, preserving old controls.
        if rev == "work":
            staged = tmp / "adrenotools"
            subprocess.run([sys.executable, "-B", ROOT / "tools/android/stage_adrenotools.py",
                            paths["ADRENOTOOLS"], staged], check=True, stdout=subprocess.DEVNULL)
            paths["ADRENOTOOLS"] = staged
        configure.extend(f"-DGTA4_{key}_DIR={path}" for key, path in paths.items())
    else:
        configure.append(f"-DGTA4_ADRENOTOOLS_DIR={tmp / 'disabled'}")
    target = "gta4recomp" if deps else "fold8check"
    commands = [configure, ["cmake", "--build", build, "--target", target, "--parallel", "5"]]
    log = ""
    for cmd in commands:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        log += result.stdout
        if result.returncode:
            break
    if logs:
        (logs / f"{name}.log").write_text(log)
    if rev in CONTROLS[1:]:
        data = (HERE.parent / "evidence/ndk-symbols.txt").read_text()
        expected = set(re.findall(r"^gta4_\w+$", data, re.MULTILINE))
        errors = re.findall(r"^ld.lld: error: (.+)$", log, re.MULTILINE)
        if result.returncode and len(expected) == 21 and set(errors) == {
                f"undefined symbol: {symbol}" for symbol in expected}:
            print(f"{name} EXPECTED LINK FAILURE: 21 missing NEON symbols", flush=True)
            return
        raise SystemExit(f"{name} failed to reproduce the known linker error\n{log[-4000:]}")
    require(result.returncode == 0, f"{name} build failed\n{log[-5000:]}")
    print(f"{name} PASS: {inspect(source, build, tools, bool(deps))}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps", type=Path, help="link full JNI with prefixes from android_deps.sh")
    parser.add_argument("--compare", action="store_true", help="also build the three historical controls")
    parser.add_argument("--logs", type=Path, help="save local logs in a new directory outside the clone")
    args = parser.parse_args()
    require(os.getenv("ANDROID_NDK_HOME"), "Set ANDROID_NDK_HOME to an installed NDK")
    ndk = Path(os.environ["ANDROID_NDK_HOME"]).resolve()
    tools = ndk / "toolchains/llvm/prebuilt" / (platform.system().lower() + "-x86_64") / "bin"
    require((tools / "llvm-nm").is_file(), f"Missing NDK tools in {tools}")
    for tool in ["cmake", "ninja"] + (["git", "tar"] if args.compare else []):
        require(shutil.which(tool), f"Add {tool} to PATH")
    if args.compare:
        for rev in CONTROLS:
            found = subprocess.run(["git", "cat-file", "-e", rev], cwd=ROOT, capture_output=True)
            require(not found.returncode, f"Missing history for {rev}. Omit --compare to test this tree.")
    if args.deps:
        args.deps = args.deps.resolve()
        for path in PREFIXES.values():
            require((args.deps / path).is_dir(), f"Missing dependency {path}")
        require((args.deps / "libadrenotools/CMakeLists.txt").is_file(), "Missing libadrenotools")
    if args.logs:
        require(not args.logs.resolve().is_relative_to(ROOT), "Keep logs outside the clone")
        require(not args.logs.exists(), "Use a new log directory")
        args.logs.mkdir(mode=0o700)
    print((ndk / "source.properties").read_text().strip(), flush=True)
    with tempfile.TemporaryDirectory(prefix="fold8-android-") as work:
        for rev in (*CONTROLS, "work") if args.compare else ("work",):
            run_check(Path(work), rev, ndk, tools, args.deps, args.logs)


if __name__ == "__main__":
    main()
