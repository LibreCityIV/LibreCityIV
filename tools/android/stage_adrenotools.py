"""Prepare the pinned Fold8 sources in a private build directory, never edit deps."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile

PATCH = Path(__file__).with_name("fold8-adrenotools.patch")
# Source archives and upstream revisions are pinned in fold8/checks/android_sources.txt.
FILES = """
CMakeLists.txt LICENSE adrenotools.pc.in gen/bcenabler_patch.h
include/adrenotools/bcenabler.h include/adrenotools/driver.h include/adrenotools/priv.h
src/bcenabler.cpp src/driver.cpp src/hook/CMakeLists.txt src/hook/file_redirect_hook.c
src/hook/gsl_alloc_hook.c src/hook/hook_impl.cpp src/hook/hook_impl.h
src/hook/hook_impl_params.h src/hook/kgsl.h src/hook/main_hook.c
lib/linkernsbypass/CMakeLists.txt lib/linkernsbypass/LICENSE
lib/linkernsbypass/android_linker_ns.cpp lib/linkernsbypass/android_linker_ns.h
lib/linkernsbypass/elf_soname_patcher.cpp lib/linkernsbypass/elf_soname_patcher.h
""".split()
PIN = "97dec4b0dda1a7a4241ce6ebe7c898bb792837e6b22381825928867d21468029"


def digest(root):
    h = hashlib.sha256()
    for name in sorted(FILES):
        h.update(name.encode() + b"\0" + hashlib.sha256((root / name).read_bytes()).digest())
    return h.hexdigest()


def stage(src, dst):
    src = src.resolve(strict=True)
    if dst.is_symlink() or src in (dst.resolve(), *dst.resolve().parents):
        raise SystemExit("Expected a private build directory outside libadrenotools")
    stamp = dst / ".fold8-stage"
    if dst.exists() and not stamp.is_file():
        raise SystemExit(f"Refusing to overwrite an unrelated directory: {dst}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dst.parent) as tmp:
        tmp = Path(tmp)
        for name in FILES:
            (tmp / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src / name, tmp / name)
        if digest(tmp) != PIN:
            raise SystemExit("Unsupported libadrenotools sources. Rebuild deps with fold8/checks/android_deps.sh")
        subprocess.run(["patch", "-s", "-f", "-F", "0", "-p1", "-i", str(PATCH.resolve())],
                       cwd=tmp, check=True, stdout=subprocess.DEVNULL)
        dst.mkdir(exist_ok=True)
        for name in FILES:
            target = dst / name
            if target.resolve() != dst.resolve() / name:
                raise SystemExit(f"Unexpected symlink in staging area: {target}")
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.is_file() or target.read_bytes() != (tmp / name).read_bytes():
                (tmp / name).replace(target)
        if not stamp.exists():
            stamp.touch()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("src", type=Path)
    parser.add_argument("dst", type=Path)
    args = parser.parse_args()
    stage(args.src, args.dst)
    # Pass exact input paths to CMake without watching the rest of the dependency tree.
    print(";".join(str(args.src / f) for f in FILES))
