"""Fold8 compiler inputs shared by the archive builder and its consumers."""
import os
from pathlib import Path
import re
import sys

import build_record as record
import ce
import lift
from tools.lift import lift_inputs

CC = "aarch64-linux-android29-clang"
TOOLS = (CC, "clang", "llvm-ar", "llvm-nm", "llvm-profdata", "llvm-readelf")


def toolchain():
    sdk = Path(os.getenv("ANDROID_HOME", Path.home() / "Library/Android/sdk"))
    ndk = Path(os.getenv("ANDROID_NDK_HOME", sdk / "ndk/28.2.13676358")).resolve()
    tag = {"darwin": "darwin-x86_64", "linux": "linux-x86_64"}[sys.platform]
    return ndk / "toolchains/llvm/prebuilt" / tag / "bin"


def compile_flags(src, opt, thinlto=False):
    return [f"-O{opt}", "-std=c11", "-DGTA4_FOLD8_CE=1", "-fPIC", "-fvisibility=hidden",
            "-ffunction-sections", "-fdata-sections", "-fno-omit-frame-pointer",
            "-I", ce.ROOT / "runtime/core", "-I", src, "-Wno-unused-label",
            "-Wno-unused-variable", "-Wno-parentheses-equality", *(["-flto=thin"] if thinlto else [])]


def portable_flags(flags, src):
    roots = {ce.ROOT / "runtime/core": "runtime/core", src: "chunks"}
    return [roots.get(arg, str(arg)) for arg in flags]


def check_options(opt, thinlto, local, hot, diagnostic, *, lowering=None):
    if opt not in ("0", "1", "2", "3") or any(type(x) is not bool for x in (thinlto, local, hot, diagnostic)):
        raise ValueError("invalid archive options")
    if hot and not local:
        raise ValueError("--hot-registers requires --local-registers")
    if local and opt not in ("1", "2"):
        raise ValueError("local registers are validated only for -O1 and -O2")
    if lowering:
        if local and (lowering["promote_registers"] or lowering["ordered_sse"]):
            raise ValueError("use --promote-registers or --ordered-sse without --local-registers or --hot-registers")
        if lowering["promote_registers"] == "experimental-fp" and not diagnostic:
            raise ValueError("experimental-fp requires --diagnostic")


def header_names(paths, src, tools):
    """Retain the directory as well as basename: NDK headers can share a filename."""
    names = set()
    for path in paths:
        path = path.resolve()
        if path == src / lift.DECLS:
            names.add(f"chunks/{lift.DECLS}")
        elif path.is_relative_to(ce.ROOT / "runtime/core"):
            names.add(str(path.relative_to(ce.ROOT)))
        elif path.is_relative_to(tools.parent):
            names.add("ndk/" + str(path.relative_to(tools.parent)))
        else:
            raise ValueError(f"unexpected compiler dependency: {path}")
    return names


def headers(names, tools, translation):
    decls = f"chunks/{lift.DECLS}"
    preamble = lift_inputs.chunk_header(**translation["lowering"])
    required = {f"runtime/core/{n}" for n in re.findall(r'#include "(.+)"', preamble) if n != lift.DECLS}
    if not (required | {decls}) <= set(names):
        raise ValueError("missing required CE headers")
    result = {decls: translation["outputs"][decls]}
    for name in sorted(set(names) - {decls}):
        if name.startswith("ndk/"):
            root, relative = tools.parent, name[4:]
        elif name.startswith("runtime/core/"):
            root, relative = ce.ROOT / "runtime/core", name[len("runtime/core/"):]
        else:
            raise ValueError("unexpected CE header origin")
        path = (root / relative).resolve()
        if not path.is_relative_to(root) or str(path.relative_to(root)) != relative:
            raise ValueError("invalid CE header path")
        result[name] = record.digest(path)
    return result


def scripts(local, hot):
    paths = ["fold8/checks/archive.py", "fold8/checks/ce_toolchain.py", "fold8/checks/pgo.py"]
    if local:
        paths += ["fold8/checks/port_codegen.py", "fold8/checks/port_leaves.c"]
    if hot:
        paths += ["fold8/checks/hot_stage.py", "tools/lift/hot_registers.py"]
    return record.hashes(ce.ROOT, paths)


def recipe(translation, tools, opt, thinlto, local, hot, diagnostic, rewritten, header_files):
    """Common to GEN and USE. Rebuild from the current checkout and NDK when packaging."""
    check_options(opt, thinlto, local, hot, diagnostic, lowering=translation["lowering"])
    if (not isinstance(rewritten, dict) or bool(rewritten) != local
            or not rewritten.keys() <= set(lift.CHUNKS)
            or any(not record.is_digest(value) or value == translation["outputs"][f"chunks/{name}"]
                   for name, value in rewritten.items())):
        raise ValueError("inconsistent local-register replacements")
    flags = portable_flags(compile_flags("chunks", opt, thinlto), "chunks")
    return dict(lift_sha256=record.identity(translation), table_sha256=translation["outputs"][f"chunks/{lift.TABLE}"],
                local_registers=local, hot_registers=hot, diagnostic=diagnostic, rewritten=rewritten,
                compiler=record.hashes(tools, TOOLS), flags=flags, headers=headers(header_files, tools, translation),
                scripts=scripts(local, hot))
