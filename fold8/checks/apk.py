"""Build and verify a local Fold8 debug APK. Does not install or launch it."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
import zlib

from android import HERE, PREFIXES, ROOT, inspect, require
import ce
import native_inputs
from native_inputs import sha, verify_dxvk
import pgo

MAIN = ROOT / "android/app/src/main"
APP_ID = "com.gta4recomp.fold8"
LAB_ID = APP_ID + ".lab3"
PLAY_ID = APP_ID + ".play"
ACTIVITY = "com.gta4recomp.MainActivity"
ANDROID = "{http://schemas.android.com/apk/res/android}"
TURNIP_SHA256 = "bea4a64ad6bfe0ebf1afeb0904ac8eded7b5a146ddf83aad2877330e172eb3f7"
TURNIP_SO = "libvulkan_freedreno.so"


def mac_java_home():
    # A portable JDK need not be registered with macOS.
    if home := os.getenv("JAVA_HOME"):
        jdk = Path(home)
        if ((jdk / "bin/javac").is_file() and (jdk / "release").is_file()
                and re.search(r'^JAVA_VERSION="17(?:[.+"-])', (jdk / "release").read_text(), re.M)):
            return str(jdk.resolve())
    return subprocess.check_output(["/usr/libexec/java_home", "-v", "17"], text=True).strip()


def run(*cmd):
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if result.stdout:
        print(result.stdout, end="", flush=True)
    require(not result.returncode, f"{cmd[0]} failed ({result.returncode})")
    return result.stdout


def sources(fixture=False):
    files = [HERE / "apk.py", HERE / "apk_jars.txt", MAIN / "AndroidManifest.xml",
             HERE / "android.py", HERE / "native_inputs.py", HERE / "ce.py", HERE.parent / "ce.json",
             HERE / "pgo.py", HERE / "build_record.py", HERE / "ce_toolchain.py", HERE / "lift.py",
             HERE.parent / "evidence/layout.txt", ROOT / "cmake/Runtime.cmake",
             ROOT / "tools/android/apply_dxvk_android_patch.py",
             ROOT / "tools/android/fold8_clock.h", ROOT / "tools/android/fold8_rotation.py",
             ROOT / "tools/android/stage_adrenotools.py", ROOT / "tools/android/fold8-adrenotools.patch"]
    if fixture:
        files.append(HERE / "android/table.c")
    for folder in (ROOT / "runtime", MAIN / "java", MAIN / "cpp", MAIN / "res"):
        files.extend(sorted(f for f in folder.rglob("*") if f.name != ".DS_Store" and f.is_file()))
    keys = [f"{f.relative_to(ROOT)} {sha(f)}" for f in files]
    return hashlib.sha256("\n".join(keys).encode()).hexdigest()


def toolchain(ndk, sdk, tools, bt):
    def version(tool):
        return subprocess.check_output([tool, "--version"], text=True).splitlines()[0]
    jdk = Path(os.environ["JAVA_HOME"])
    return {
        "ndk": (ndk / "source.properties").read_text().strip(),
        "python": platform.python_version(), "zlib": zlib.ZLIB_RUNTIME_VERSION,
        "ndk_headers": native_inputs.tree(tools.parent / "sysroot/usr/include"),
        "clang": version(tools / "clang"), "cmake": version("cmake"), "ninja": version("ninja"),
        "jdk": next(line for line in (jdk / "release").read_text().splitlines()
                    if line.startswith("JAVA_VERSION=")),
        "build_tools": bt.name, "android_jar": sha(sdk / "platforms/android-34/android.jar"),
        "kotlin_jars": sha(HERE / "apk_jars.txt"),
        "tools_sha256": {path.name: sha(path) for path in (
            ndk / "build/cmake/android.toolchain.cmake", tools / "clang", tools / "ld.lld",
            tools / "llvm-strip", tools / "llvm-ar", bt / "lib/d8.jar", bt / "aapt2",
            bt / "lib/apksigner.jar", bt / "zipalign", jdk / "release",
            tools.parent / "sysroot/usr/lib/aarch64-linux-android/libc++_shared.so")},
    }


def navigation_lab(args):
    # The lock and caller addresses belong to the current CE map.
    return (args.lab or bool(getattr(args,"play",None))) and not (args.legacy_archive or args.fixture)


def build_inputs(args, ndk, sdk, tools, bt):
    archive = None
    if args.archive:
        archive = pgo.archive_info(args.archive, legacy=args.legacy_archive, diagnostic=args.diagnostic)
        require(sha(args.turnip) == TURNIP_SHA256, "Expected Turnip v27.0.0-20261222-A8xx")
    require(pgo.config(args.archive) == args.pgo, "Training inputs changed")
    deps = native_inputs.checked(args.deps, args.dxvk_variant)
    tool_versions = toolchain(ndk, sdk, tools, bt)
    require(deps["tools"]["ndk"] == tool_versions["ndk"] and
            deps["tools"]["compiler_sha256"] == {name: tool_versions["tools_sha256"][name]
                                                  for name in ("clang", "ld.lld", "llvm-ar")},
            "Native dependencies and APK require the same NDK")
    rev = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, capture_output=True)
    return {"commit": rev.stdout.strip() if rev.returncode == 0 else None,
            "source_sha256": sources(args.fixture), "ce": ce.check_contract(),
            "archive": archive, "archive_sha256": sha(args.archive) if args.archive else None,
            "mode": args.pgo[0], "training_id": args.pgo[1], "legacy": args.legacy_archive,
            "diagnostic": args.diagnostic, "fixture": args.fixture, "runtime_thinlto": args.thinlto,
            **({"play": args.play} if getattr(args, "play", None) else {}),
            **({"pass953": True} if args.pass953 else {}),
            **({"entity_links": True} if args.entity_links else {}),
            **({"navigation_lab": True} if navigation_lab(args) else {}),
            "turnip_sha256": TURNIP_SHA256 if args.archive else None,
            "android": {"abi": "arm64-v8a", "min_sdk": 29, "target_sdk": 34},
            "dependencies": deps, "toolchain": tool_versions}


def kotlin(cache, offline):
    cache.mkdir(exist_ok=True)
    jars = []
    for line in (HERE / "apk_jars.txt").read_text().splitlines():
        expected, suffix = line.split()
        jar = cache / Path(suffix).name
        if not jar.is_file():
            require(not offline, f"Missing {jar} in offline mode")
            partial = jar.with_suffix(".part")
            run("curl", "-fsSL", "--retry", "3", "--connect-timeout", "15", "--max-time", "180",
                "https://repo.maven.apache.org/maven2/" + suffix, "-o", partial)
            require(sha(partial) == expected, f"Download checksum failed for {jar.name}")
            partial.replace(jar)
        require(sha(jar) == expected, f"Cached checksum failed for {jar.name}")
        jars.append(str(jar))
    return os.pathsep.join(jars), cache / "kotlin-stdlib-1.9.25.jar"


def check_linked_game(symbols, linked, imports):
    """A complete archive alone does not guarantee a complete final DSO."""
    def leaves(names):
        return sorted(s for s in names if re.fullmatch("L_[0-9A-F]{8}", s))

    expected = leaves(symbols)
    require(len(set(expected)) == len(expected) and leaves(linked) == expected,
            "Linked CE functions differ from the input archive")
    require(not any(s.startswith("APerformanceHint_") for s in imports),
            "ADPF must remain optional on API 29")


def check_link_callers(nm):
    """Keep both pool operations behind --wrap, including direct calls and the dispatch table."""
    # Checking wrapper exports alone misses calls inlined within a chunk.
    callers = {"L_01484710": ("L_013C0930", "L_014EA760", "L_014EA660"),
               "L_01484820": ("L_013C0AF0", "L_014EA0A0", "L_014EA0F0")}
    owners = {}
    imports = {key: set() for key in callers}
    for row in nm.splitlines():
        member, _, column = row.rpartition(": ")
        fields = column.split()
        if not member or len(fields) < 2:
            continue
        name, kind = fields[:2]
        if kind == "U":
            if name in imports:
                imports[name].add(member)
        elif kind in ("T", "D", "R"):
            owners[name] = member
    for key, direct in callers.items():
        users = {owners.get(name) for name in (*direct, "g_gta4_lifted_funcs")}
        require(key in owners and None not in users and owners[key] not in users and imports[key] == users,
                f"Unverified CE entity-link callers for {key}")


def check_iv_hooks(linked, pass953, *, entity_links=False, play=False):
    # The ordinary Android game must leave the particle, motion and wet
    # lighting callbacks alone. Only the diagnostic build may observe them.
    expected = {"0144F670", "015B5D20", "015DDBC0"}
    if play:
        expected.add("01366080")
    if entity_links:
        expected.update(("01484710", "01484820"))
    if pass953:
        expected.update(("012EE720", "012F0310", "0147FBF0", "01456AB0",
                         "01206EB0", "01206D30", "016013E0"))
    actual = {s[9:] for s in linked if re.fullmatch("__wrap_L_[0-9A-F]{8}", s)}
    require(actual == expected, f"Unexpected CE hook inventory: {sorted(actual ^ expected)}")


def build_directory(out, tag, inputs):
    # CMake caches absolute paths. They are local cache keys only, never part
    # of the portable build record or compiled into the app.
    key = native_inputs.digest([str(ROOT), str(out), inputs["source_sha256"], inputs["toolchain"],
                                inputs["runtime_thinlto"], inputs["dependencies"]["inputs"]["includes_and_sources"]])
    return out / tag / key / "android"


def cached_native(args, ndk, tools, build):
    # A replaced DSO can have the same public symbols, timestamps and PGO
    # sections (especially OFF vs USE). Cover the entire incremental build,
    # including the object files, static archives, hooks and Ninja graph.
    stamp = build.parent / "native.sha256"
    require(not build.is_symlink() and not stamp.is_symlink(), "Unexpected native cache symlink")
    if build.exists() and (not stamp.is_file() or stamp.read_text() != native_inputs.tree(build)):
        stale = Path(tempfile.mkdtemp(prefix="unverified-", dir=build.parent))
        build.rename(stale / build.name)
        print(f"Rebuilding unverified native cache; retained in {stale}", flush=True)
    libs = native(args, ndk, tools, build)
    checksum = native_inputs.tree(build)
    with tempfile.TemporaryDirectory(dir=build.parent) as tmp:
        staged = Path(tmp) / stamp.name
        staged.write_text(checksum)
        staged.replace(stamp)
    return libs, checksum


def native(args, ndk, tools, build):
    build.mkdir(parents=True, exist_ok=True)
    archive = args.archive
    mode, training_id, profile = args.pgo
    if args.fixture:
        archive = build / "empty.a"
        obj = build / "empty.o"
        run(tools / "aarch64-linux-android29-clang", "-fPIC", "-fvisibility=hidden",
            "-I", ROOT / "runtime/core", "-c", HERE / "android/table.c", "-o", obj)
        # Never append to a leftover archive (including stale extra members).
        fresh = build / "empty.new.a"
        fresh.unlink(missing_ok=True)
        run(tools / "llvm-ar", "rcsD", fresh, obj)
        if not archive.is_file() or sha(fresh) != sha(archive):
            fresh.replace(archive)
        else:
            fresh.unlink()
    else:
        symbols = subprocess.check_output([tools / "llvm-nm", "-g", "-j", "--defined-only", archive],
                                          text=True).splitlines()
        require({"g_gta4_lifted_count", "g_gta4_lifted_funcs"} <= set(symbols),
                "Missing dispatch table in --archive")
        addresses = sorted(s[2:] for s in symbols if re.fullmatch("L_[0-9A-F]{8}", s))
        pgo.check_dispatch(addresses)
        spec = ce.check_contract()
        require(len(addresses) == spec["dispatch_count"] and
                hashlib.sha256("\n".join(addresses).encode()).hexdigest() == spec["dispatch_sha256"],
                "Archive dispatch differs from fold8/ce.json")
        members = subprocess.check_output([tools / "llvm-ar", "t", archive], text=True).splitlines()
        pgo.check_members(members, symbols, args.pgo)
        print(f"Lifted symbols: {len(addresses)}", flush=True)

    if args.entity_links:
        check_link_callers(subprocess.check_output(
            [tools / "llvm-nm", "-A", "-g", "--format=posix", archive], text=True))
    run("cmake", "-S", MAIN / "cpp", "-B", build, "-G", "Ninja",
        f"-DCMAKE_TOOLCHAIN_FILE={ndk}/build/cmake/android.toolchain.cmake",
        "-DANDROID_ABI=arm64-v8a", "-DANDROID_PLATFORM=android-29", "-DANDROID_STL=c++_shared",
        "-DCMAKE_BUILD_TYPE=Release", "-DGTA4_LINK_RUNTIME=ON",
        f"-DGTA4_ENABLE_THINLTO={'ON' if args.thinlto else 'OFF'}",
        "-DGTA4_PLAY_CHECK=" + ("ON" if args.play == "check" else "OFF"),
        "-DGTA4_PLAY=" + ("ON" if args.play else "OFF"),
        "-DGTA4_IV_WEATHER=" + ("OFF" if args.fixture else "ON"),
        "-DGTA4_IV_ENTITY_LINKS=" + ("ON" if args.entity_links else "OFF"),
        "-DGTA4_CE_NAV_WAKE=" + ("ON" if navigation_lab(args) else "OFF"),
        "-DGTA4_IV_GETUP=" + ("ON" if args.pass953 and not args.fixture else "OFF"),
        "-DGTA4_PASS953=" + ("ON" if args.pass953 else "OFF"),
        "-DGTA4_LINK_LIFTED_ARCHIVE=ON", f"-DGTA4_LIFTED_ARCHIVE={archive}",
        f"-DGTA4_GAME_PGO={mode}", f"-DGTA4_GAME_PGO_ID={training_id}",
        f"-DGTA4_GAME_PROFDATA={profile}",
        "-DCMAKE_SHARED_LINKER_FLAGS=-Wl,--no-undefined,--thinlto-jobs=4",
        *(f"-DGTA4_{key}_DIR={args.deps / path}" for key, path in PREFIXES.items()))
    run("cmake", "--build", build, "--target", "gta4recomp", "--parallel", "5")
    print(inspect(ROOT, build.parent, tools, True), flush=True)
    elf = subprocess.check_output([tools / "llvm-readelf", "-SW", build / "libgta4recomp.so"], text=True)
    require(("__llvm_prf_cnts" in elf) == (mode == "GEN"),
            "Final ELF does not match CE instrumentation mode")
    if not args.fixture:
        def nm(*opts):
            return subprocess.check_output([tools / "llvm-nm", "-j", *opts, build / "libgta4recomp.so"],
                                           text=True).splitlines()
        linked = nm("--defined-only")
        check_linked_game(symbols, linked, nm("-D", "--undefined-only"))
        check_iv_hooks(linked, args.pass953, entity_links=args.entity_links, play=bool(args.play))
    hooks = build / "libadrenotools/src/hook"
    libs = [build / "libgta4recomp.so"]
    # Package the dependencies actually given to CMake. Check its staging
    # area independently, including when Ninja did not need to relink.
    for name in native_inputs.SHARED:
        lib = args.deps / name
        require(sha(lib) == sha(build / lib.name), f"Stale native stage: {lib.name}")
        libs.append(lib)
    libs.append(tools.parent / "sysroot/usr/lib/aarch64-linux-android/libc++_shared.so")
    libs.extend(hooks / f"lib{name}.so" for name in
                ("main_hook", "hook_impl", "gsl_alloc_hook", "file_redirect_hook"))
    return libs


def check_jni(classes):
    """Check descriptors, including nullable ByteArray, not just exported names."""
    bytecode = subprocess.check_output(["javap", "-s", "-private", "-classpath", classes, ACTIVITY],
                                       text=True)
    methods = re.findall(r" native \S+ (native\w+)\(.*?\);\s+descriptor: (\S+)", bytecode)
    declared = dict(methods)
    require(len(declared) == len(methods), "Overloaded JNI method requires a signature-specific export")
    types = {"void": "V", "jint": "I", "jboolean": "Z", "jfloat": "F", "jlong": "J",
             "jstring": "Ljava/lang/String;", "jobject": "Ljava/lang/Object;", "jbyteArray": "[B"}
    bridge = (MAIN / "cpp/jni_bridge.cpp").read_text()
    pattern = r"JNIEXPORT (\w+) JNICALL\s+Java_com_gta4recomp_MainActivity_(native\w+)\(([^)]*)\)"
    native = {}
    for result, name, params in re.findall(pattern, bridge):
        args = [p.split()[0] for p in params.split(",")]
        require(args[:2] == ["JNIEnv", "jobject"], f"Unexpected JNI receiver for {name}")
        native[name] = "(" + "".join(types[t] for t in args[2:]) + ")" + types[result]
    mismatch = sorted(n for n in declared.keys() | native.keys() if declared.get(n) != native.get(n))
    require(declared and not mismatch, f"JNI descriptor mismatch: {mismatch}")
    # Calls made in the opposite direction also need the session identifier.
    callback = re.findall(r'GetMethodID\(\w+,\s*"onNativeRumble",\s*"([^"]+)"\)', bridge)
    actual = re.findall(r" void onNativeRumble\(.*?\);\s+descriptor: (\S+)", bytecode)
    require(callback == actual == ["(JIIII)V"], "JNI descriptor mismatch: onNativeRumble")
    print(f"Checked {len(native)} JNI descriptors and onNativeRumble", flush=True)


def frontend(args, tmp, sdk, bt):
    framework = sdk / "platforms/android-34/android.jar"
    cp, stdlib = kotlin(args.out / "kotlin", args.offline)
    manifest = ET.parse(MAIN / "AndroidManifest.xml")
    root = manifest.getroot()
    root.set("package", args.app_id)
    for perm in root.findall("uses-permission"):
        if perm.get(ANDROID + "name") != "android.permission.VIBRATE":
            root.remove(perm)
    app = root.find("application")
    app.attrib.pop(ANDROID + "requestLegacyExternalStorage", None)
    label = "LibreCity IV · USB Test 3" if args.lab else "LibreCity IV"
    if args.play:
        label = "LibreCity IV · Vanilla+" if args.play == "release" else "LibreCity IV · Play check"
    app.set(ANDROID + "label", "Fold8 · Link test" if args.fixture else label)
    if args.fixture:
        app.set(ANDROID + "testOnly", "true")
    app.find("activity").set(ANDROID + "name", ACTIVITY)
    manifest.write(tmp / "AndroidManifest.xml", encoding="utf-8", xml_declaration=True)

    run(bt / "aapt2", "compile", "--dir", MAIN / "res", "-o", tmp / "res.zip")
    run(bt / "aapt2", "link", "-I", framework, "--manifest", tmp / "AndroidManifest.xml",
        "--min-sdk-version", "29", "--target-sdk-version", "34", *([] if args.play == "release" else ["--debug-mode"]),
        "--version-code", "2" if args.play == "release" else "1",
        "--version-name", "Vanilla+ R4" if args.play == "release" else ("fixture" if args.fixture else "ce-debug"),
        "-o", tmp / "base.apk", tmp / "res.zip")
    sources = sorted((MAIN / "java").rglob("*.kt"))
    inputs = [HERE / "apk.py", HERE / "apk_jars.txt", framework, bt / "lib/d8.jar",
               Path(os.environ["JAVA_HOME"]) / "release", *sources]
    def dex_key():
        return native_inputs.digest([args.play, [(f.name, sha(f)) for f in inputs]])
    key = dex_key()
    cache = args.out / ("dex-" + key)
    if cache.exists():
        require(sha(cache / "classes.dex") == (cache / "sha256").read_text(),
                f"Corrupted DEX cache: {cache}")
        check_jni(cache / "classes")
        print("Reusing DEX", flush=True)
        return cache / "classes.dex"
    stage = tmp / "frontend"
    stage.mkdir()
    classes = stage / "classes"
    run("java", "-Xmx1536m", "-cp", cp, "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler",
        "-no-stdlib", "-no-reflect", "-jvm-target", "17", "-classpath", f"{framework}:{stdlib}",
        "-d", classes, *sources)
    check_jni(classes)
    run(bt / "d8", "--release" if args.play == "release" else "--debug", "--min-api", "29", "--lib", framework, "--output", stage,
        *sorted(classes.rglob("*.class")), stdlib)
    require(list(stage.glob("*.dex")) == [stage / "classes.dex"], "Expected one classes.dex")
    require(key == dex_key(), "Kotlin inputs changed during compilation")
    (stage / "sha256").write_text(sha(stage / "classes.dex"))
    stage.rename(cache)
    return cache / "classes.dex"


def check_payload(apk, libraries, dex_sha256, variant):
    """Check bytes from the signed ZIP, not the files used to stage it."""
    with zipfile.ZipFile(apk) as z:
        names = z.namelist()
        require(len(names) == len(set(names)), "Duplicate APK member")
        require(z.getinfo("resources.arsc").compress_type == zipfile.ZIP_STORED,
                "Compressed resource table")
        expected = {f"lib/arm64-v8a/{name}": info["packaged_sha256"]
                    for name, info in libraries.items()}
        expected["classes.dex"] = dex_sha256
        require({n for n in names if n.startswith("lib/") or n.endswith(".dex")} == set(expected),
                "Unexpected native libraries or DEX")
        for name, wanted in expected.items():
            with z.open(name) as src:
                h = hashlib.sha256()
                for block in iter(lambda: src.read(1024 * 1024), b""):
                    h.update(block)
            require(h.hexdigest() == wanted, f"Packaged bytes differ: {name}")
        if TURNIP_SO in libraries:
            require(libraries[TURNIP_SO]["packaged_sha256"] == TURNIP_SHA256,
                    "Packaged Turnip differs from pinned A8xx")
        verify_dxvk(z.read("lib/arm64-v8a/libdxvk_d3d9.so"), variant)
        require(z.testzip() is None, "Invalid ZIP")


def package(args, libs, dex, tmp, tools, bt):
    before = {lib.name: sha(lib) for lib in libs}
    require(len(before) == len(libs), "Duplicate library names")
    libraries = {}
    dex_hash = sha(dex)
    with zipfile.ZipFile(tmp / "base.apk", "a", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr(zipfile.ZipInfo("classes.dex"), dex.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
        for lib in libs:
            stripped = tmp / lib.name
            if lib.name == TURNIP_SO:
                stripped = lib  # Preserve the exact pinned driver binary.
            else:
                run(tools / "llvm-strip", "--strip-unneeded", "-o", stripped, lib)
            elf = subprocess.check_output([tools / "llvm-readelf", "-hlnW", stripped], text=True)
            alignments = [int(l.split()[-1], 16) for l in elf.splitlines() if l.strip().startswith("LOAD ")]
            require("AArch64" in elf and alignments and min(alignments) >= 16384,
                    f"Unexpected ELF or insufficient alignment: {lib.name}")
            ids = re.findall(r"^\s*Build ID: ([0-9a-f]+)$", elf, re.M)
            require(len(ids) == 1 if lib.name == "libgta4recomp.so" else len(ids) <= 1,
                    f"Unexpected ELF build ID: {lib.name}")
            libraries[lib.name] = {"input_sha256": before[lib.name], "packaged_sha256": sha(stripped),
                                   "build_id": ids[0] if ids else None}
            entry = zipfile.ZipInfo(f"lib/arm64-v8a/{lib.name}")
            entry.compress_type = zipfile.ZIP_DEFLATED
            with stripped.open("rb") as src, z.open(entry, "w") as dst:
                shutil.copyfileobj(src, dst)
    run(bt / "zipalign", "4", tmp / "base.apk", tmp / "aligned.apk")
    apk = tmp / "signed.apk"
    if args.play:
        key = args.out / "play.p12"
        require(key.is_file() and not key.is_symlink() and "IV_PLAY_SIGN" in os.environ,
                "Missing local Play signer")
        run(bt / "apksigner", "sign", "--ks", key, "--ks-key-alias", "ivplay",
            "--ks-pass", "env:IV_PLAY_SIGN", "--v4-signing-enabled", "false", "--out", apk, tmp / "aligned.apk")
    else:
        key = args.out / "fold8-debug.p12"
        if not key.exists():
            run("keytool", "-genkeypair", "-keystore", key, "-storepass", "android", "-alias", "fold8debug",
                "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000", "-dname", "CN=Fold8 Debug")
        run(bt / "apksigner", "sign", "--ks", key, "--ks-key-alias", "fold8debug",
            "--ks-pass", "pass:android", "--v4-signing-enabled", "false", "--out", apk, tmp / "aligned.apk")
    verify = run(bt / "apksigner", "verify", "--verbose", "--print-certs", apk)
    certs = re.findall(r"^Signer #\d+ certificate SHA-256 digest: ([0-9a-fA-F]{64})$", verify, re.M)
    require(len(certs) == 1, "Expected one APK signing certificate")
    run(bt / "zipalign", "-c", "4", apk)
    badge = run(bt / "aapt2", "dump", "badging", apk)
    if args.play:
        require(("application-debuggable" in badge) == (args.play == "check"), "Wrong Play mode")
    require(("testOnly=" in badge) == args.fixture, "Unexpected testOnly flag")
    require(f"package: name='{args.app_id}'" in badge and f"launchable-activity: name='{ACTIVITY}'" in badge,
            "Unexpected Android package or launcher")
    require(set(re.findall(r"uses-permission[^:]*: name='([^']+)'", badge)) == {"android.permission.VIBRATE"},
            "Unexpected permission set")
    check_payload(apk, libraries, dex_hash, args.dxvk_variant)
    require({lib.name: sha(lib) for lib in libs} == before and sha(dex) == dex_hash,
            "Native libraries or DEX changed during packaging")
    return apk, {"libraries": libraries, "dex_sha256": dex_hash,
                 "certificate_sha256": certs[0].lower(), "apk_sha256": sha(apk)}


def publish(apk, dest, inputs, output, *, app_id=APP_ID):
    # An atomic rename of the APK is the commit point. A failed update always
    # leaves the previous APK's content-addressed record reachable.
    require(app_id in (APP_ID, LAB_ID, PLAY_ID) and (app_id == LAB_ID) == dest.stem.endswith("-lab")
            and (app_id == PLAY_ID) == dest.stem.endswith(("-play-check","-play-release")),
            "Package does not match destination")
    record = {"schema": 1, "package": app_id, "tag": dest.stem, "inputs": inputs, **output}
    path = dest.parent / "records" / output["apk_sha256"] / (native_inputs.digest(record) + ".json")
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = apk.with_suffix(".json")
    tmp.write_bytes(native_inputs.encoded(record))
    require(json.loads(tmp.read_bytes()) == record and sha(apk) == output["apk_sha256"],
            "Invalid APK or build record")
    tmp.replace(path)
    apk.replace(dest)
    return path


def package_tag(args):
    mode = args.pgo[0]
    require(not args.fixture or not (args.legacy_archive or args.diagnostic),
            "Fixture requires the game DXVK recipe and no archive flags")
    require(mode != "GEN" or not (args.legacy_archive or args.diagnostic),
            "Training requires a reviewed GEN archive and game DXVK")
    tag = "fixture" if args.fixture else {"OFF": "ce", "GEN": "ce-gen", "USE": "ce-use"}[mode]
    if args.legacy_archive:
        tag += "-legacy"
    if args.diagnostic:
        tag += "-diagnostic-" + args.dxvk_variant
    if getattr(args, "pass953", False):
        require(args.diagnostic and args.dxvk_variant == "game", "Pass953 needs the game DXVK recipe")
        tag += "-pass953"
    if getattr(args, "entity_links", False):
        require(args.lab and not (args.fixture or args.legacy_archive),
                "Entity links require a current CE archive and --lab")
        tag += "-links"
    if getattr(args, "lab", False):
        require(not args.fixture, "An empty fixture cannot be a lab build")
        tag += "-lab"
    if getattr(args, "play", None):
        require(mode == "USE" and not args.lab and not args.diagnostic and not args.legacy_archive,
                "Play needs a trained standalone game")
        tag += "-play-" + args.play
    return tag


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--archive", type=Path, help="Local ARM64 archive containing game functions")
    mode.add_argument("--fixture", action="store_true", help="Empty dispatch table, test-only APK")
    parser.add_argument("--out", type=Path, required=True, help="Private working directory outside the clone")
    parser.add_argument("--deps", type=Path, required=True, help="Directory created by android_deps.sh")
    parser.add_argument("--offline", action="store_true", help="Require cached compiler jars")
    parser.add_argument("--play", choices=("check", "release"), help="Isolated Vanilla+ IV")
    parser.add_argument("--lab", action="store_true", help="Separate offline package and storage for device trials")
    parser.add_argument("--entity-links", action="store_true", help="Test recursive CE drawable cleanup in Lab")
    parser.add_argument("--legacy-archive", action="store_true", help="Separate control APK with a pre-manifest archive")
    parser.add_argument("--diagnostic", action="store_true", help="Separate diagnostic APK; allow experimental lift modes")
    parser.add_argument("--pass953", action="store_true", help="Diagnostic carrec953 overpass scene with FoldInputs")
    parser.add_argument("--dxvk-variant", choices=native_inputs.VARIANTS, default="game",
                        help="Require this exact DXVK build; non-game variants imply --diagnostic")
    parser.add_argument("--turnip", type=Path, default=os.getenv("FOLD8_TURNIP_SO"),
                        help="Turnip v27.0.0-20261222-A8xx library (or FOLD8_TURNIP_SO)")
    args = parser.parse_args()
    args.app_id = PLAY_ID if args.play else (LAB_ID if args.lab else APP_ID)
    args.diagnostic |= args.dxvk_variant != "game" or args.pass953
    args.out, args.deps = args.out.resolve(), args.deps.resolve()
    require(not args.out.is_relative_to(ROOT), "Keep the APK and signing key outside the clone")
    require(all((args.deps / folder).is_dir() for folder in PREFIXES.values()), "Missing native dependencies")
    if args.archive:
        args.archive = args.archive.resolve()
        require(args.archive.is_file(), f"Missing {args.archive}")
        require(args.turnip and args.turnip.is_file(), "Pass --turnip or set FOLD8_TURNIP_SO")
    os.umask(0o077)
    args.out.mkdir(exist_ok=True, parents=True)
    lock = (args.out / ".build.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    sdk = Path(os.getenv("ANDROID_HOME", Path.home() / "Library/Android/sdk")).resolve()
    ndk = Path(os.getenv("ANDROID_NDK_HOME", sdk / "ndk/28.2.13676358")).resolve()
    tools = ndk / "toolchains/llvm/prebuilt" / (platform.system().lower() + "-x86_64") / "bin"
    bt = sdk / "build-tools/35.0.0"
    if platform.system() == "Darwin":
        os.environ["JAVA_HOME"] = mac_java_home()
    os.environ["PATH"] = f"{os.environ['JAVA_HOME']}/bin:{sdk}/cmake/3.22.1/bin:{os.environ['PATH']}"
    for name in ("CFLAGS", "CXXFLAGS", "LDFLAGS", "CPATH", "C_INCLUDE_PATH", "CPLUS_INCLUDE_PATH",
                 "CCC_OVERRIDE_OPTIONS", "DEPENDENCIES_OUTPUT", "COMPILER_PATH"):
        os.environ.pop(name, None)
    os.environ["SOURCE_DATE_EPOCH"] = "946684800"
    os.environ["TZ"] = "UTC"
    args.pgo = pgo.config(args.archive)
    # Runtime and JNI have always used ThinLTO, even when the lifted archive
    # contains native objects. Keep these two build settings independent.
    args.thinlto = True
    tag = package_tag(args)
    inputs = build_inputs(args, ndk, sdk, tools, bt)
    print(f"Source SHA-256 {inputs['source_sha256']}\nArchive SHA-256 {inputs['archive_sha256']}", flush=True)
    # A changed header with an old mtime is invisible to Ninja's depfile logic.
    # Keep the previous build intact and reuse it only with the same inputs.
    build = build_directory(args.out, tag, inputs)
    with tempfile.TemporaryDirectory(dir=args.out) as folder:
        tmp = Path(folder)
        libs, checksum = cached_native(args, ndk, tools, build)
        if args.archive:
            driver = tmp / TURNIP_SO
            shutil.copyfile(args.turnip, driver)
            require(sha(driver) == TURNIP_SHA256, "Turnip changed while building")
            libs.append(driver)
        dex = frontend(args, tmp, sdk, bt)
        apk, output = package(args, libs, dex, tmp, tools, bt)
        for name in native_inputs.SHARED:
            require(output["libraries"][Path(name).name]["input_sha256"] ==
                    inputs["dependencies"]["inputs"]["libraries"][name], f"Changed dependency: {name}")
        if args.pgo[0] == "GEN":
            build_id = pgo.training_build_id(tools / "llvm-readelf", apk, args.pgo[1])
            print(f"Training ELF build ID {build_id}", flush=True)
        require(inputs == build_inputs(args, ndk, sdk, tools, bt) and native_inputs.tree(build) == checksum,
                "Inputs changed during build. Run again.")
        dest = args.out / f"fold8-{tag}.apk"
        record = publish(apk, dest, inputs, output, app_id=args.app_id)
        print(f"PASS: {dest}\nAPK SHA-256 {output['apk_sha256']}\nBuild record: {record}")


if __name__ == "__main__":
    main()
