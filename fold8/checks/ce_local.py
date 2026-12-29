"""Isolated NDK experiment. Only the pinned paths are supported."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

import archive
import ce_cases as ce
import ce_jit
import ce_aot
import ce_compare
import port_codegen

REVIEWED = {
    "01199040": "8d4657a0ba66970baf1535babba931d303fe686e50a9aef5a06a48fa5d9748cf",
    "01153270": "f1fe8ba7f7d76ba10a57a4f82a3377b563275c1078ae2bd62ad71d553ccd38d5",
    "01198FA0": "5ddd0e56bd60397553291b74b9362d15b4f99ac4c95b779023879bbe04666c76",
    "011A84B0": "66db1dc10aa3e64d044736e42949ef94ccef62e8668667540bf37779f0af491c",
    "011A8530": "324383874e8513e00ff56dc8c91cbd09cc95842ff3650f813e83d5250c3bc329",
    "00D9E020": "ce3909881cb736285e2d700f97121f4af2966f568243911a5a912aec2b919107",
    "00DC0720": "f2343240403166dfdde5c4a41ae2b97c687a4e215930971ac6ab9e6062c3beaa",
    "011A83F0": "70e3a7c698bdaa4f2f81463b1e39c9e412fa1e85df16dba459d41fb9b5fafced",
    "01007C90": "339d83bd243175bb8b1deab57951289e745012e9acc556cc36b7d7bae2ab6dfd",
    "010BFF30": "2caca53491ede5489764633c6ecef50b6e3f976c38b1d6aad5646beb6c497ce3",
    "01227440": "7bfe0b00019e986ab97d50526ccc6848e995724b8b275e843892d12013dd70af",
    "011A94D0": "a55f900fab0355304818b9252976a0fee58b40be2ba5694a17bdade231b431d7",
}
HEADER = """#define GTA4_USE_LOCAL_MEM 1
#include "cpu.h"
#include "cpu_fpu_ext.h"
#include "gta4_lifted_decls.h"
uint8_t *g_gta4_mem_base;
"""
COMMON_TRAPS = """
#include "cpu.h"
void dispatch_jmp(CPU *c, uint32_t va) { __builtin_trap(); }
void gta4_dispatch_ic_slow(CPU *c, uint32_t va, gta4_ic_slot_t *s) { __builtin_trap(); }
void L_0112C940(CPU *c) { __builtin_trap(); }
void L_011A80C0(CPU *c) { __builtin_trap(); }
"""
TRAPS = COMMON_TRAPS + """
void L_011A8E40(CPU *c) { __builtin_trap(); }
void L_011A9650(CPU *c) { __builtin_trap(); }
"""


def local(body):
    # Keep x87 on the original CPU. Commit and reload at every call boundary.
    fields = "eax ecx edx ebx esp ebp esi edi cf zf sf of pf af df".split()
    fields.extend(f"xmm[{i}]" for i in range(8))
    before = "\n".join(f"    c->{f} = state->{f};" for f in fields)
    after = "\n".join(f"    state->{f} = c->{f};" for f in fields)
    head, rest = body.split("\n{", 1)
    rest = re.sub(r"\b(fpop|fpush|fst)\(c\b", r"\1(state", rest)
    rest = re.sub(r"\b(L_[0-9A-F]{8}|GTA4_CALL_IC|dispatch_jmp)\(c\b([^;]*);",
                  lambda m: "{\n" + after + "\n" + m[1] + "(state" + m[2] + ";\n" + before + "\n}", rest)
    return (head.replace("__restrict c)", "__restrict state)") +
            "\n{\n    CPU temp; CPU *c = &temp;\n" + before +
            rest[:-1].replace("return;", "goto commit;") + "commit:\n" + after + "\n}")


def offsets(body):
    # Only for the address experiment. The checked build must complete first.
    return re.sub(r"\b((?:rd|wr)(?:8|16|32|64|ss|xm))\(\((c->e\w+) \+ (0x0000[\dA-F]{4}u)\)",
                  r"\1(offset32(\2, \3)", body)


def source(code, mode):
    # Keep exported entries for standalone inputs. Inline two small callees
    # only in the dedicated comparison. Both arms still model the guest stack.
    force = {"010BFF30", "00D9E020"} if "inline" in mode else set()
    defs = []
    check = "guard" in mode or "nowrap" in mode
    if check:
        fail = "__builtin_trap()" if "guard" in mode else "__builtin_unreachable()"
        defs.append("static inline uint32_t offset32(uint32_t a, uint32_t b) { uint32_t r; "
                    "if (__builtin_add_overflow(a, b, &r)) " + fail + "; return r; }")
    for va in sorted(code, key=lambda x: x not in force):
        body = code[va] if mode == "original" else local(code[va])
        if check:
            body = offsets(body)
        attr = "always_inline" if va in force else "noinline"
        defs.append(f"__attribute__(({attr})) " + body)
    return HEADER + "\n".join(defs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("exe", "chunks", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    opt = parser.parse_args()
    image = ce_jit.read_image(opt.exe)
    units = port_codegen.locate_leaves(opt.chunks.glob("gta4_chunk_*.c"), REVIEWED)
    code = {k: port_codegen.reviewed_leaf(units[k].read_text(), k, v) for k, v in REVIEWED.items()}
    rows = []
    with tempfile.TemporaryDirectory() as work:
        traps = Path(work) / "traps.c"
        traps.write_text(TRAPS)
        # Diagnostic only. The ELF and the synthetic guest do not overlap here.
        # Never change Android address allocation or the repository header.
        header = (archive.ce.ROOT / "runtime/core/cpu.h").read_text()
        original = "#define GTA4_PTR_M(m, a) ((void *)((m) + (uint64_t)(uint32_t)(a)))"
        if header.count(original) != 1:
            raise ValueError("unexpected memory window")
        flat = Path(work) / "identity"
        flat.mkdir()
        (flat / "cpu.h").write_text(header.replace(original, "#define GTA4_PTR_M(m, a) ((void *)(uintptr_t)(uint32_t)(a))"))
        for level in (1, 2):
            baseline = {}
            modes = ("original", "local")
            if level == 2:
                modes += ("local_inline", "local_flat", "local_inline_flat", "local_guard",
                          "local_nowrap", "local_guard_flat", "local_nowrap_flat")
            for mode in modes:
                identity = "flat" in mode
                file = (flat if identity else Path(work)) / f"{mode}{level}.c"
                file.write_text(source(code, mode))
                lib = file.with_suffix(".elf")
                cc = archive.toolchain() / "aarch64-linux-android29-clang"
                subprocess.run([cc, *archive.compile_flags(opt.chunks, level), "-nostdlib", "-static",
                                "-Wl,-e,L_01007C90", file, traps, "-o", lib], check=True)
                for case in ce.cases():
                    if f'{case["va"]:08X}' not in REVIEWED:
                        continue
                    name = case["name"]
                    answer = ce_aot.run(case, image, lib, probe=True, flat=identity)
                    ce_compare.validate(name, ce.reference(case, image), answer)
                    state = answer["state"], answer["scratch"]
                    if baseline.setdefault(name, state) != state:
                        raise ValueError(f"{name}: control state mismatch")
                    info = ce_compare.metrics(answer["trace"], True, flat=identity)
                    rows.append(dict(case=name, opt=level, mode=mode, **info))
    ce_compare.write_csv(opt.out, rows)


if __name__ == "__main__":
    main()
