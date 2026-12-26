"""Exercise the actual XCHG lifter and inspect Android codegen without a device or game."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile

import ce
import lift

HERE = Path(__file__).resolve().parent
FORMS = {"ecx": "8701", "esi": "8706", "esp": "870424", "locked": "f08701",
         "base": "8700", "index": "874484fc", "stack": "872424", "fs": "648701"}
SITES = {0x017EA7AE: "esp", 0x017EB903: "ecx", 0x017EB981: "ecx",
         0x017EBA76: "esi", 0x017EBAF9: "esi"}


def generate(pcrecomp):
    module = pcrecomp.resolve() / "tools/lift"
    if hashlib.sha256((module / "lift32_cpu.py").read_bytes()).hexdigest() != lift.PCRECOMP_SHA256:
        raise ValueError("expected pcrecomp e3a44f0")
    os.environ["DW8_PCRECOMP_DIR"] = str(module)
    from tools.lift import gta4_lift as gta
    lifter = gta.GTA4Lifter(None, lift.BASE, 0x01AEB000)

    def decode(raw):
        instruction, = lifter.md.disasm(bytes.fromhex(raw), lift.BASE + 4096)
        return instruction

    code = {}
    for name, raw in {**FORMS, "regs": "87c1", "bytes": "86c4"}.items():
        ins = decode(raw)
        old = " ".join(gta.Lifter.translate(lifter, ins, set()))
        new = " ".join(lifter.translate(ins, set()))
        if lifter._insn_flag_effects(ins) != (0, 0):
            raise ValueError(f"{name} unexpectedly depends on flags")
        for flags in (0, gta.ALL_FLAGS):
            if new != " ".join(lifter.translate_opt(ins, set(), flags)):
                raise ValueError(f"optimized translation differs for {name}")
        if name in FORMS:
            if new.count("atomic_xchg32(") != 1 or "rd32(" in new or "wr32(" in new:
                raise ValueError(f"expected a single atomic operation for {name}")
            # Capstone reports the memory operand first. Also exercise the other order.
            ins.operands = ins.operands[::-1]
            if new != " ".join(lifter.translate_opt(ins, set(), 0)):
                raise ValueError(f"reversing operands changed {name}")
            code["old_" + name] = old
        elif new != old or "atomic" in new:
            raise ValueError(f"register-only translation changed for {name}")
        code[name] = new

    for raw in ("8601", "668701", "678700", "658701"):
        try:
            lifter.translate_opt(decode(raw), set(), 0)
        except NotImplementedError:
            continue
        raise ValueError(f"unsupported memory XCHG accepted: {raw}")

    # Split the pinned translator's output to schedule a complete second exchange
    # in the old read/write gap. Never execute this negative control concurrently.
    read, _, write = code["old_ecx"].partition(";")
    if "rd32(" not in read or "wr32(" not in write:
        raise ValueError("review the pinned negative control")
    code["split"] = read + "; x_old_ecx(&cpu[1]); " + write
    return code


def check_chunks(before, after, code):
    """Only these five old statements may change in a rerun of the pinned CE lift."""
    for directory in (before, after):
        if (directory / "complete").read_text().strip() != ce.CE_SHA256:
            raise ValueError("expected a complete CE lift")
    seen = set()
    files = [f"gta4_chunk_{index:03}.c" for index in range(256)]
    for filename in [*files, "gta4_lifted_table.c", "gta4_lifted_decls.h"]:
        data = (before / "chunks" / filename).read_bytes()
        for m in re.finditer(rb"/\* ([0-9A-F]{8}): (?:lock )?xchg [^\n]*ptr", data):
            va = int(m[1], 16)
            if va not in SITES or va in seen:
                raise ValueError(f"unexpected XCHG at {va:#x}")
            seen.add(va)
            name = SITES[va]
            marker = b" /* " + m[1] + b":"
            old = code["old_" + name].encode() + marker
            if data.count(old) != 1:
                raise ValueError(f"expected split XCHG at {va:#x}")
            data = data.replace(old, code[name].encode() + marker)
        if data != (after / "chunks" / filename).read_bytes():
            raise ValueError(f"unexpected change in {filename}")
    if seen != SITES.keys():
        raise ValueError("missing CE XCHG")
    print("PASS: 258 files, only five expected memory XCHGs changed")


def probe(code, ndk):
    with tempfile.TemporaryDirectory(prefix="fold8-xchg-") as work:
        directory = Path(work)
        (directory / "exchange.inc").write_text("\n".join(
            f"void x_{name}(CPU *c) {{ uint8_t *const _gta4_m = g_gta4_mem_base; "
            f"(void)_gta4_m; {stmt} }}" for name, stmt in code.items()))
        for local in (False, True):
            flags = ["-std=c11", "-DGTA4_FOLD8_CE=1", "-I", ce.ROOT / "runtime/core",
                     "-I", directory, HERE / "xchg.c"]
            if local:
                flags.insert(0, "-DGTA4_USE_LOCAL_MEM=1")
            exe = directory / "probe"
            subprocess.run(["clang", "-O2", "-fsanitize=address,undefined",
                            "-fno-sanitize-recover=all", "-pthread", *flags, "-o", exe], check=True)
            subprocess.run([exe], check=True, timeout=30)
            asm = subprocess.check_output([ndk / "aarch64-linux-android29-clang", "-O1", "-fPIC",
                                           "-S", *flags, "-o", "-"], text=True)
            for name in code:
                body = asm.split(f"\nx_{name}:", 1)[1].split(".Lfunc_end", 1)[0]
                swp = re.findall(r"\b(?:__aarch64_swp4_acq_rel|swpal|ldaxr|stlxr)\b", body)
                atomic = (["__aarch64_swp4_acq_rel"], ["swpal"], ["ldaxr", "stlxr"])
                expected = atomic if name in FORMS else ([],)
                if swp not in expected:
                    raise ValueError(f"review code generation for {name}: {swp}")
            print(f"PASS: NDK ARM64, local={local}, {len(FORMS)} atomic functions, "
                  f"{len(code) - len(FORMS)} controls", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pcrecomp", required=True, type=Path)
    parser.add_argument("--ndk-bin", required=True, type=Path)
    parser.add_argument("--before", type=Path)
    parser.add_argument("--after", type=Path)
    args = parser.parse_args()
    if bool(args.before) != bool(args.after):
        parser.error("provide both lift directories or neither")
    generated = generate(args.pcrecomp)
    probe(generated, args.ndk_bin)
    if args.before:
        check_chunks(args.before, args.after, generated)
