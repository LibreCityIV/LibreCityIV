"""Motion Lab only. Use IV's episode-2 transition at a single verified CE site.

Limit the choice used in FusionFix 5.1.2 PedDeathAnimFixFromTBoGT to an
identified player KO B. Stage the owner's exact translation beside the
build and keep its remaining conditions intact.
"""
import hashlib
from pathlib import Path
import subprocess
import tempfile

import port_codegen

TASK = "0165BE90"
REVIEWED = "f11487cb51568786d602e3351ff43d40bcc3a87957412ca879573f236e599798"
SITE = "0165BEA2"
CONSTRUCTOR = "01659FB0"
PROVENANCE = {
    CONSTRUCTOR: "84a9d717a500b5d5ae6d71b669bac24979baed937d272c77d397bb4867123bc4",
    "014F0C80": "e4f01540a030b18fe00023818817ebb8a1162f60d7dfeccfe32190a170a0391a",
    "0165A850": "776a784ec1282e21d428c6e103f45f47910f94e6dd057824303b58c02bdf5517",
}


def with_fall(text):
    original = port_codegen.reviewed_leaf(text, TASK, REVIEWED)
    lines = [s for s in original.splitlines() if f"/* {SITE}:" in s]
    branch = "if (!c->zf) goto L_0165BED2;"
    if len(lines) != 1 or not lines[0].strip().startswith(branch):
        raise ValueError("unexpected counter fall gate")
    # Keep the second guard (already handled), the NM pool test and all
    # subsequent stock fallbacks. No writes to the global episode number.
    scoped = "extern int gta4_paired_fall(CPU *); if (!c->zf && !gta4_paired_fall(c)) goto L_0165BED2;"
    updated = original.replace(lines[0], lines[0].replace(branch, scoped))
    return text.replace(original, updated, 1)


def stage(chunks, manifest):
    paths = port_codegen.locate_leaves(chunks.glob("gta4_chunk_*.c"), {TASK: REVIEWED, **PROVENANCE})
    for va, fingerprint in PROVENANCE.items():
        unit = paths[va]
        data = unit.read_bytes()
        if hashlib.sha256(data).hexdigest() != manifest["outputs"]["chunks/"+unit.name]:
            raise ValueError("counter fall caller changed")
        # Neither ld --wrap nor lift.py intercepts a call in the same unit.
        if va == CONSTRUCTOR and b"L_01659FB0(c)" in data:
            raise ValueError("local death constructor call would skip tracking")
        port_codegen.reviewed_leaf(data.decode(), va, fingerprint)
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
