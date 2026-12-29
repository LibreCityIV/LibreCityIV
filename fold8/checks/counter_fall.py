"""Motion Lab only. Use IV's episode-2 transition at a single verified CE site.

The same choice as FusionFix 5.1.2 PedDeathAnimFixFromTBoGT. Neither
game sources nor a port of the task belong here. Stage the owner's exact
translation beside the build and keep its remaining conditions intact.
"""
import hashlib
from pathlib import Path
import subprocess
import tempfile

import port_codegen

TASK = "0165BE90"
REVIEWED = "f11487cb51568786d602e3351ff43d40bcc3a87957412ca879573f236e599798"
SITE = "0165BEA2"


def with_fall(text):
    original = port_codegen.reviewed_leaf(text, TASK, REVIEWED)
    lines = [s for s in original.splitlines() if f"/* {SITE}:" in s]
    if len(lines) != 1 or not lines[0].strip().startswith("if (") or "goto " not in lines[0]:
        raise ValueError("unexpected counter fall gate")
    # Keep the second guard (already handled), the NM pool test and all
    # subsequent stock fallbacks. No writes to the global episode number.
    updated = original.replace(lines[0], "    (void)0; /* Motion Lab: check eligibility in IV. */")
    return text.replace(original, updated, 1)


def stage(chunks, manifest):
    paths = port_codegen.locate_leaves(chunks.glob("gta4_chunk_*.c"), {TASK: REVIEWED})
    src = paths[TASK]
    raw = src.read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest["outputs"]["chunks/"+src.name]:
        raise ValueError("counter fall input changed")
    return src, with_fall(raw.decode()).encode()


def android_object(lift, lib, tools, build):
    """Supply one object before the unchanged static archive. Keep the table."""
    import archive
    import ce_toolchain
    import pgo

    info = pgo.archive_info(lib, diagnostic=True)
    if info["mode"] != "OFF" or info["thinlto"] or info["recipe"]["rewritten"]:
        raise ValueError("use an ordinary diagnostic CE archive without training or other rewrites")
    if archive.generation.checked(lift)[0] != info['lift']:
        raise ValueError("counter fall needs the exact lift of this archive")
    chunks = lift.resolve() / "chunks"
    src, updated = stage(chunks, info["lift"])
    name = src.stem + ".o"
    baseline = subprocess.check_output([tools / "llvm-ar", "p", lib, name])
    flags = ce_toolchain.compile_flags(chunks, info["opt"])

    def compile_at(directory):
        dest = tmp / name
        subprocess.run([tools / ce_toolchain.CC, *flags, "-c", src.name, "-o", dest],
                       cwd=directory, check=True, env=archive.compiler_env())
        return dest

    with tempfile.TemporaryDirectory(dir=build) as work:
        tmp = Path(work)
        if compile_at(chunks).read_bytes() != baseline:
            raise ValueError("counter fall control does not match the archive")
        (tmp / src.name).write_bytes(updated)
        obj = compile_at(tmp)
        data = obj.read_bytes()
        if data == baseline:
            raise ValueError("counter fall did not change the object")
        result = build / ("counter_fall-" + hashlib.sha256(data).hexdigest() + ".o")
        if not result.is_file() or result.read_bytes() != data:
            obj.replace(result)
        return result
