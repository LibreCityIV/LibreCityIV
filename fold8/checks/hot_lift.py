"""Check the staged a6 regions in isolation and count NDK code sites for whole functions."""
import argparse
import hashlib
from collections import Counter
from pathlib import Path
import random
import re
import struct
import subprocess
import sys
import tempfile

import archive
import ce
import port_codegen

sys.path.insert(0, str(ce.ROOT))
from tools.lift import hot_registers as hot

HEADER = '#define GTA4_USE_LOCAL_MEM 1\n#include "cpu.h"\n#include "cpu_fpu_ext.h"\n'
GUEST = 1 << 36  # separate from the ELF, stack, CPU and exit trampoline


def selected(chunks):
    import hot_stage

    if (chunks.parent / "complete").read_text().strip() != ce.CE_SHA256:
        raise ValueError("use a complete CE translation")
    locations = port_codegen.locate_leaves(chunks.glob("gta4_chunk_*.c"), hot_stage.REVIEWED)
    for va in hot.HOT_FUNCTIONS:
        original = port_codegen.reviewed_leaf(locations[va].read_text(), va, hot_stage.REVIEWED[va])
        modified = hot_stage.stage_chunk(original, {va})
        lines = original.splitlines()
        regions = [lines[a:b] for a, b in hot.hot_regions(original)]
        if not regions or modified.count("/* Fold8 local transfers */") != len(regions):
            raise ValueError("unexpected staged region count")
        yield va, original, modified, regions


def compile_code(root, chunks, output, text, opt, *, link=False):
    tools = archive.toolchain()
    src = root / "probe.c"
    src.write_text(text)
    flags = archive.compile_flags(chunks, opt)
    extra = ["-nostdlib", "-static", "-Wl,-e,base_0"] if link else ["-c"]
    subprocess.run([tools / "aarch64-linux-android29-clang", *flags, *extra, src, "-o", output],
                   check=True)


def code_sites(root, chunks, functions, opt, variant):
    """Count static instructions, including all ARM64 load/store sites irrespective of base."""
    obj = root / "functions.o"
    text = HEADER + '#include "gta4_lifted_decls.h"\n' + "\n".join(f[variant] for f in functions)
    compile_code(root, chunks, obj, text, opt)
    dis = subprocess.check_output([archive.toolchain() / "llvm-objdump", "-d",
                                   "--no-show-raw-insn", obj], text=True)
    ops = {}
    current = None
    for line in dis.splitlines():
        label = re.match(r"^[0-9a-f]+ <L_([0-9A-F]{8})>:", line)
        ins = re.match(r"^\s*[0-9a-f]+:\s+(\S+)", line)
        if line.endswith(">:"):
            current = None
            if label:
                current = ops[label[1]] = Counter()
        elif ins and current is not None:
            current["instructions"] += 1
            if ins[1].startswith(("ld", "st")):
                current["memory"] += 1
    sizes = port_codegen.symbols(archive.toolchain(), obj)
    if set(ops) != set(hot.HOT_FUNCTIONS) or any(
            sizes[va] != 4*o["instructions"] for va, o in ops.items()):
        raise ValueError(f"unexpected ARM64 symbol extents: {sizes}, {ops}")
    return ops


def differential(root, chunks, functions, opt, trials):
    import register_arm64 as arm
    from unicorn import UC_HOOK_MEM_READ_UNMAPPED, UC_HOOK_MEM_WRITE_UNMAPPED
    from unicorn.arm64_const import (UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_PC,
                                    UC_ARM64_REG_LR, UC_ARM64_REG_SP)

    sections = [(va, lines) for va, _, _, runs in functions for lines in runs]
    bodies = [HEADER, "const unsigned layout[] = {sizeof(CPU), offsetof(CPU, xmm), offsetof(CPU, ic)};"]
    for i, (_, lines) in enumerate(sections):
        for label, body in (("base", lines), ("local", hot.localize_hot_moves(lines))):
            bodies.append(f"void {label}_{i}(CPU * __restrict c, uint8_t * const _gta4_m) {{")
            bodies.extend(body)
            bodies.append("}")
    elf = root / "regions"
    compile_code(root, chunks, elf, "\n".join(bodies), opt, link=True)
    nm = subprocess.check_output([archive.toolchain() / "llvm-nm", "-S", elf], text=True)
    symbols = {parts[3]: int(parts[0], 16) for parts in map(str.split, nm.splitlines()) if len(parts) == 4}
    cpu = arm.load(elf.read_bytes())
    size, xmm, ic = struct.unpack("<III", cpu.mem_read(symbols["layout"], 12))
    cpu.mem_map(arm.STATE + 4096, ((size-1)//4096)*4096)
    cpu.reg_write(UC_ARM64_REG_X0, arm.STATE)
    cpu.reg_write(UC_ARM64_REG_X1, GUEST)
    cpu.reg_write(UC_ARM64_REG_LR, arm.EXIT)
    cpu.reg_write(UC_ARM64_REG_SP, arm.STACK+65536)
    context = cpu.context_save()
    pages = {}
    rand = random.Random(901)
    state = bytearray(rand.randbytes(size))
    special = b"".join(struct.pack("<I", word) for word in arm.SPECIAL)

    def allocate(uc, _access, address, width, _value, _data):
        # Sparse 4 GiB flat guest space. Adjacent pages allow an unaligned
        # vector starting at the last byte. Never mask or alter guest addresses.
        page = address & ~4095
        if not GUEST <= page <= GUEST + (1 << 32):
            return False
        initial = seed if seed else hashlib.shake_128(salt + struct.pack("<Q", page)).digest(4096)
        uc.mem_map(page, 4096)
        uc.mem_write(page, initial)
        pages[page] = initial
        return True

    cpu.hook_add(UC_HOOK_MEM_READ_UNMAPPED | UC_HOOK_MEM_WRITE_UNMAPPED, allocate)

    def invoke(pc):
        cpu.context_restore(context)
        cpu.mem_write(arm.STATE, bytes(state))
        cpu.mem_write(arm.STACK, bytes(65536))
        cpu.emu_start(pc, arm.EXIT, count=4096)
        if cpu.reg_read(UC_ARM64_REG_PC) != arm.EXIT or cpu.reg_read(UC_ARM64_REG_SP) != arm.STACK+65536:
            raise ValueError("invalid ARM64 return")
        memory = {}
        for page, initial in pages.items():
            result = cpu.mem_read(page, 4096)
            if result != initial:
                memory[page] = result
            cpu.mem_unmap(page, 4096)
        pages.clear()
        return cpu.mem_read(arm.STATE, size), memory

    for i, (va, _) in enumerate(sections):
        for j in range(trials):
            state[:ic] = rand.randbytes(ic)
            salt, seed = rand.randbytes(32), None
            if j % 2:
                k = (4*(j//2)) % len(special)
                pattern = special[k:] + special[:k]
                seed = (pattern * (4096//len(pattern)+1))[:4096]
                state[xmm:xmm+128] = seed[:128]
                # Shared bases, partial overlap, 32-bit wrap and page crossings.
                base = (0xfffffff0 + j//2) & 0xffffffff
                for r in range(8):
                    struct.pack_into("<I", state, r*4, (base + (r if j & 2 else 0)) & 0xffffffff)
            if invoke(symbols[f"base_{i}"]) != invoke(symbols[f"local_{i}"]):
                raise ValueError(f"{va} region {i} trial {j} full state mismatch")
    print(f"-O{opt} {len(sections)*trials} paired ARM64 exits, all {size} CPU bytes and guest writes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chunks", type=Path, required=True)
    parser.add_argument("--trials", type=int, default=64)
    parser.add_argument("--opt", choices=("1", "2"), default="2")
    args = parser.parse_args()
    if args.trials < 2:
        parser.error("at least two trials")
    functions = list(selected(args.chunks))
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        before, after = [code_sites(root, args.chunks, functions, args.opt, i) for i in (1, 2)]
        print("function regions statements instructions_before after ld_st_before after")
        for va, _, _, runs in functions:
            print(va, len(runs), sum(map(len, runs)), before[va]["instructions"],
                  after[va]["instructions"], before[va]["memory"], after[va]["memory"], flush=True)
        for group in (hot.HOT_FUNCTIONS[:5], hot.HOT_FUNCTIONS[5:]):
            for metric in ("instructions", "memory"):
                if sum(after[va][metric] - before[va][metric] for va in group) >= 0:
                    raise ValueError("no reduction in a reviewed group")
        differential(root, args.chunks, functions, args.opt, args.trials)


if __name__ == "__main__":
    main()
