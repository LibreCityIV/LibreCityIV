"""Assemble a desktop application from a prepared kit and local tools."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile

import launcher
import mods
import sources

HERE = Path(__file__).resolve().parent
TITLE = "LibreCity IV Builder"


def copy(root, out, paths):
    for rel in paths:
        path = root / rel
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if path.is_dir():
            shutil.copytree(path, target)
        else:
            shutil.copy2(path, target)


def ndk_files(opts, base):
    win = opts.target == "windows"
    if "28.2.13676358" not in (opts.ndk / "source.properties").read_text():
        raise ValueError("Expected NDK r28c")
    root = opts.ndk / "toolchains/llvm/prebuilt" / ("windows-x86_64" if win else "darwin-x86_64")
    files = ["NOTICE", "lib/clang/19/include", "sysroot/usr/include",
             "lib/clang/19/lib/linux/libclang_rt.builtins-aarch64-android.a",
             "lib/clang/19/lib/linux/aarch64/libatomic.a", "lib/clang/19/lib/linux/aarch64/libunwind.a"]
    syslib = Path("sysroot/usr/lib/aarch64-linux-android")
    files.append(syslib / "29")
    files.extend(syslib / f.name for f in (root / syslib).iterdir() if f.is_file())
    suffix = ".exe" if win else ""
    files.extend(f"bin/{tool}{suffix}" for tool in
                 ("clang", "ld.lld", "llvm-nm", "llvm-ar", "llvm-readelf", "llvm-strip"))
    files.extend(["bin/libxml2.dll", "bin/libwinpthread-1.dll"] if win else
                 ["lib/libc++.dylib", "lib/libc++abi.dylib", "lib/libxml2.2.dylib"])
    copy(root, base / "ndk", files)
    if "35.0.0" not in (opts.tools / "source.properties").read_text():
        raise ValueError("Expected Android Build Tools 35.0.0")
    copy(opts.tools, base / "android",
         ["lib/apksigner.jar", "aapt2" + suffix, "zipalign" + suffix, "NOTICE.txt",
          *(["libwinpthread-1.dll", "lib64/libwinpthread-1.dll"] if win else ["lib64/libc++.dylib"])])


def mac_launcher(dest):
    contents = dest / "Contents"
    (contents / "MacOS").mkdir(parents=True)
    plist = dict(CFBundleName=TITLE, CFBundleExecutable="Builder", CFBundlePackageType="APPL",
                 CFBundleIdentifier="org.librecityiv.builder", CFBundleVersion="1",
                 CFBundleShortVersionString="0.1.0",
                 NSHighResolutionCapable=True, LSMinimumSystemVersion="13.0")
    (contents / "Info.plist").write_bytes(plistlib.dumps(plist))
    start = contents / "MacOS/Builder"
    subprocess.run(["cc", "-arch", "arm64", "-mmacosx-version-min=13.0", "-Os", "-Wall",
                    "-Wextra", "-Werror", HERE / "launcher_mac.c", "-o", start], check=True)
    base = contents / "Resources"
    base.mkdir()
    return base


def mac_app(dest, opts):
    base = mac_launcher(dest)
    subprocess.run([opts.java / "bin/jlink", "--add-modules", "java.base,java.logging,jdk.crypto.ec",
                    "--strip-debug", "--no-header-files", "--no-man-pages", "--output", base / "java"],
                   check=True)
    return base


def mod_library(base, pack=None):
    """Only listed, unmodified files. Artist downloads and local merges stay on the user's PC."""
    dest = base / "mods"
    dest.mkdir()
    shutil.copyfile(HERE / "MODS.md", dest / "Credits.txt")
    if pack is None:
        return
    for item in mods.assets():
        if not item.owners <= sources.BUNDLED:
            continue
        target = dest / item.sha
        shutil.copy2(pack / item.path, target)
        with target.open("rb") as f:
            if target.stat().st_size != item.size or hashlib.file_digest(f, "sha256").hexdigest() != item.sha:
                raise ValueError(f"Incorrect mod input: {item.path}")


def assemble(opts, dest):
    if opts.target == "mac":
        base = mac_app(dest, opts)
    else:
        base = dest
        launcher.windows(Path(os.environ["ANDROID_NDK_HOME"]), base)
        shutil.copytree(opts.java, base / "java")
    ndk_files(opts, base)
    shutil.copytree(opts.python, base / "python")
    install_app(base, opts.kit, opts.catalog, opts.modpack)


def install_app(base, kit, catalog=False, modpack=None):
    manifest = kit / "kit.json"
    files = json.loads(manifest.read_bytes())["files"]
    if any(Path(rel).is_absolute() or ".." in Path(rel).parts for rel in files):
        raise ValueError("Unsafe kit paths")
    copy(kit, base / "kit", ["kit.json", *files])
    copy(HERE, base / "app", ["engine.py", "main.py", "window.py", "worker.py",
                              "mods.py", "assets.tsv", "inputs.py", "sources.py",
                              "acquire.py", "archives.py"])
    if catalog or modpack:
        mod_library(base, modpack)
    (base / "app/kit.sha256").write_text(hashlib.sha256(manifest.read_bytes()).hexdigest() + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=["mac", "windows"], required=True)
    for name in ("out", "kit", "ndk", "tools", "java", "python"):
        parser.add_argument("--" + name, type=Path, required=True)
    edition = parser.add_mutually_exclusive_group()
    edition.add_argument("--catalog", action="store_true", help="Enable mod selection without bundling data")
    edition.add_argument("--modpack", type=Path, help="Preload local files for a private build")
    opts = parser.parse_args()
    dest = opts.out.resolve()
    if dest.exists() or dest.is_relative_to(HERE.parent):
        parser.error("Choose a new destination outside Git")
    if opts.target == "mac" and dest.suffix != ".app":
        parser.error("Use a .app name")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        stage = Path(temp) / "Bundle"
        stage.mkdir()
        assemble(opts, stage)
        stage.rename(dest)
    print(dest)


if __name__ == "__main__":
    main()
