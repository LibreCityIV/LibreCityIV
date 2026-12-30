#!/usr/bin/env bash
# Build the isolated Apple Silicon visual host. No Android installation, profile
# changes, package installation or network requests are part of this script.
set -euo pipefail
umask 077
exec "${PYTHON:-python3}" -B - "$0" "$@" <<'PY'
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

script = Path(sys.argv[1]).resolve()
tools, repo = script.parent, script.parents[2]
sys.path.insert(0, str(tools))
from ce_hooks import visual_hooks
p = argparse.ArgumentParser(prog=script.name, description="Build Mac Visual offline from local inputs.")
p.add_argument("--out", type=Path, required=True, help="dedicated external build directory")
inputs = p.add_mutually_exclusive_group(required=True)
inputs.add_argument("--lift", type=Path, help="complete CE translation from fold8/checks/lift.py")
inputs.add_argument("--archive", type=Path, help="Mach-O archive with sibling lifted.json")
inputs.add_argument("--deps-only", action="store_true", help="prepare and check dependencies, then exit")
deps = p.add_mutually_exclusive_group()
deps.add_argument("--deps", type=Path, default=repo / "build/deps_mac", help="installed dependencies")
deps.add_argument("--sources", type=Path, help="local DXVK, DirectXMath, zlib-ng and OpenAL Soft trees")
p.add_argument("--openal", type=Path, help="build OpenAL Soft locally instead of using installed library")
p.add_argument("--opt", choices=["0", "1"], help="translation optimization level (default 1)")
p.add_argument("--melee-dodge", action="store_true", help="include the optional CE player dodge hook")
p.add_argument("--melee-reply", action="store_true", help="test simultaneous release and punch during a duel")
p.add_argument("--duel", action="store_true", help="enable Mac-only sparring observations")
p.add_argument("--city", action="store_true", help="add the street particle and skinning hooks to --duel")
p.add_argument("--mods", action="store_true", help="allow a read-only mod pack in --city")
p.add_argument("--ff512", action="store_true", help="use a --mods archive built with lift.py --fusion")
p.add_argument("--counter-fall", action="store_true", help="test IV's episode-2 transition for the player's two KO B counters only")
p.add_argument("--jobs", type=int, choices=range(1, 5), default=3)
p.add_argument("--prefix", type=Path, default=os.getenv("GTA4_BREW_PREFIX", "/opt/homebrew"),
               help="prefix containing SDL2 and FFmpeg")
a = p.parse_args(sys.argv[2:])
if a.city and not a.duel:
    p.error("--city requires --duel")
if a.mods and not a.city:
    p.error("--mods requires --city")
if a.ff512 and not (a.mods and a.archive):
    p.error("--ff512 requires --mods and an explicit --archive built with --fusion")
if a.melee_reply and (not a.duel or a.melee_dodge):
    p.error("--melee-reply requires --duel without --melee-dodge")
# Both use the same lifted input call. Select the behavior only at link time.
input_hook = a.melee_dodge or a.melee_reply
if a.opt and not a.lift:
    p.error("--opt is only applicable with --lift")
if platform.system() != "Darwin" or platform.machine() != "arm64":
    p.error("requires native arm64 macOS")
out = a.out.resolve()
prefix = a.prefix.resolve()
base = (a.sources or a.deps).resolve()
al = a.openal or (base / "openal-soft" if a.sources else None)
jobs = str(a.jobs)
for path in [repo, base, al, a.lift]:
    if path and (out.is_relative_to(path.resolve()) or path.resolve().is_relative_to(out)):
        p.error(f"keep --out separate from {path}")
out.mkdir(mode=0o700, parents=True, exist_ok=True)
marker = out / ".mac-visual-build"
if not marker.exists() and any(i.name != ".build.lock" for i in out.iterdir()):
    p.error("use an empty directory for the first build")
lock = (out / ".build.lock").open("a")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    p.error("output directory is already in use")
if marker.is_file():
    if marker.read_text() != str(repo):
        p.error("output belongs to another clone")
else:
    marker.write_text(str(repo))

def require(directory, names):
    for name in names:
        if not (directory / name).is_file():
            p.error(f"missing input: {directory / name}")

def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def fingerprint(paths):
    rows = []
    for path in paths:
        files = sorted(path.rglob("*")) if path.is_dir() else [path]
        for f in files:
            if ".git" not in f.relative_to(path).parts and f.is_file():
                rows.append((str(f.relative_to(path)), sha(f)))
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()

def run(*cmd, **kwargs):
    subprocess.run(cmd, check=True, **kwargs)

def build(src, binary, target, *options):
    run("cmake", "-S", src, "-B", binary, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release", *options)
    run("cmake", "--build", binary, "--parallel", jobs, "--target", target)

def check_archive(archive):
    proof = archive.with_name("lifted.json")
    require(archive.parent, [archive.name, proof.name])
    data = json.loads(proof.read_text())
    if ("ff512" in data) != a.ff512:
        p.error("FusionFix selection does not match the CE archive")
    if a.ff512:
        from ff_stage import checked
        a.ff_dir = checked(archive.parent, data["ff512"])
    if bool(data.get("counter_fall")) != a.counter_fall or bool(data.get("paired_fall")) != a.counter_fall:
        p.error("counter fall selection does not match the CE archive")
    hooks = visual_hooks(repo, melee_dodge=input_hook, duel=a.duel, counter_fall=a.counter_fall,
                         city=a.city, mods=a.mods)
    if (set(data.get("hooks", {})) != set(hooks)
            or data.get("archive") != sha(archive) or data.get("opt") not in ("0", "1")):
        p.error("CE archive or hook inventory does not match lifted.json")
    run("xcrun", "lipo", archive, "-verify_arch", "arm64")
    return data["archive"]

def dependencies():
    folders = ["DirectXMath", "dxvk", "zlib-ng"]
    files = ["DirectXMath/Inc/DirectXMath.h", "dxvk/include/dxvk/d3d9.h",
             "dxvk/lib/libdxvk_d3d9.dylib", "zlib-ng/include/zlib.h", "zlib-ng/lib/libz.a"]
    if a.sources:
        require(base, ["DirectXMath/Inc/DirectXMath.h", "dxvk/meson.build", "zlib-ng/CMakeLists.txt",
                       "dxvk/include/native/directx/d3d9.h", "dxvk/include/vulkan/include/vulkan/vulkan.h",
                       "dxvk/include/spirv/include/spirv/unified1/spirv.h",
                       "dxvk/subprojects/dxbc-spirv/meson.build", "dxvk/subprojects/libdisplay-info/meson.build"])
    else:
        require(base, files)
    required = files + ["openal/include/AL/al.h", "openal/lib/libopenal.a"]
    if not al:
        require(base, required)
        return base
    require(al, ["CMakeLists.txt"])
    src_hash = fingerprint([base / d for d in folders] + [al, script, tools / "build_macos_deps.sh",
                                                        tools / "apply_dxvk_macos_patch.py"])
    stamp = out / "native.json"
    cfg = [src_hash, str(prefix), str(base), str(al.resolve()), os.getenv("GTA4_MAC_CPU", "native"),
           subprocess.check_output(["xcrun", "--show-sdk-build-version"], text=True),
           subprocess.check_output(["xcrun", "clang", "--version"], text=True)]
    if stamp.is_file():
        old = json.loads(stamp.read_text())
        cached = out / old["build"] / "install"
        if (cached.resolve().is_relative_to(out) and old["config"] == cfg
                and cached.is_dir() and fingerprint([cached]) == old["installed"]):
            require(cached, required)
            return cached
    work = Path(tempfile.mkdtemp(prefix="native-", dir=out))
    install = work / "install"
    install.mkdir()
    for folder in folders:
        dest = (work if a.sources else install) / folder
        shutil.copytree(base / folder, dest, ignore=shutil.ignore_patterns(".git"))
    if a.sources:
        run("bash", tools / "build_macos_deps.sh", env=dict(os.environ, GTA4_MAC_LOCAL_DEPS="1",
            GTA4_MAC_DEPS_BUILD_ROOT=str(work), GTA4_BREW_PREFIX=str(prefix), GTA4_JOBS=jobs))
    build(al.resolve(), work / "al", "install", "-DCMAKE_CXX_FLAGS_RELEASE=-O1 -DNDEBUG",
          f"-DCMAKE_INSTALL_PREFIX={install / 'openal'}", "-DLIBTYPE=STATIC",
          *("-DALSOFT_" + name + "=OFF" for name in ("EXAMPLES", "TESTS", "UTILS", "BACKEND_COREAUDIO",
            "INSTALL_CONFIG", "INSTALL_HRTF_DATA", "INSTALL_AMBDEC_PRESETS", "INSTALL_EXAMPLES")))
    require(install, required)
    tmp = work / "receipt.json"
    tmp.write_text(json.dumps(dict(build=work.name, config=cfg, installed=fingerprint([install]))))
    tmp.replace(stamp)
    return install

try:
    if sys.version_info < (3, 11):
        p.error("requires Python 3.11 or newer")
    for cmd in ["cmake", "ninja", "xcrun"]:
        if not shutil.which(cmd):
            p.error(f"{cmd} not found in PATH")
    require(prefix, ["include/SDL2/SDL.h", "include/libavformat/avformat.h"] +
            ["lib/lib" + name + ".dylib" for name in ("SDL2", "avformat", "avcodec", "swresample", "swscale", "avutil")])
    if a.archive:
        archive = a.archive.resolve()
        archive_hash = check_archive(archive)
    deps_dir = dependencies()
    if a.deps_only:
        print(deps_dir)
        sys.exit(0)
    if a.lift:
        run(sys.executable, "-B", tools / "lift.py", "--lift", a.lift.resolve(), "--out", out / "lift",
            "--opt", a.opt or "1", "--jobs", jobs, *(["--melee-dodge"] if input_hook else []),
            *(["--duel"] if a.duel else []), *(["--counter-fall"] if a.counter_fall else []),
            *(["--city"] if a.city else []), *(["--mods"] if a.mods else []))
        archive = out / "lift/libgta4lifted.a"
        archive_hash = check_archive(archive)
    binary = out / "build"
    stamp = out / "host.json"
    key = [archive_hash, fingerprint([deps_dir]), str(prefix), str(deps_dir), str(archive)]
    host = binary / "mac_visual"
    if host.exists() and (not stamp.exists() or json.loads(stamp.read_text()) != [key, sha(host)]):
        host.unlink()  # Force relinking after an archive replacement preserving old timestamps.
    build(repo, binary, "mac_visual", "-DGTA4_MAC_VISUAL=ON", f"-DGTA4_LIFTED_ARCHIVE={archive}",
          "-DGTA4_IV_DODGE=" + ("ON" if a.melee_dodge else "OFF"),
          "-DGTA4_MAC_REPLY=" + ("ON" if a.melee_reply else "OFF"),
          "-DGTA4_IV_PAIRED_FALL=" + ("ON" if a.counter_fall else "OFF"),
          "-DGTA4_MAC_DUEL_PROBE=" + ("ON" if a.duel else "OFF"),
          "-DGTA4_MAC_CITY=" + ("ON" if a.city else "OFF"),
          "-DGTA4_MAC_MODS=" + ("ON" if a.mods else "OFF"),
          "-DGTA4_MAC_FF_DIR=" + (str(a.ff_dir) if a.ff512 else ""),
          f"-DGTA4_DEPS_MAC_DIR={deps_dir}", f"-DGTA4_BREW_PREFIX={prefix}")
    if sha(archive) != archive_hash:
        p.error("CE archive changed during link")
    if a.ff512:
        from ff_stage import checked
        checked(archive.parent, a.ff_dir.name[3:])
    stamp.write_text(json.dumps([key, sha(host)]))
    print(host)
except (OSError, ValueError, subprocess.CalledProcessError) as e:
    sys.exit(f"build_visual: {e}")
PY
