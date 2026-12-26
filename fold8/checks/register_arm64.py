"""Compare archive leaves with the original C and optionally with x86 CE instructions."""
import argparse
from pathlib import Path
import random
import struct
import subprocess
import tempfile

import archive
import ce
import lift
import pgo
from port_codegen import LEAVES, locate_leaves, reviewed_leaf
from unicorn import (Uc, UC_ARCH_ARM64, UC_ARCH_X86, UC_MODE_ARM, UC_MODE_32, UC_HOOK_CODE,
                     UC_PROT_READ, UC_PROT_EXEC, UC_PROT_WRITE, arm64_const, x86_const)
from unicorn.arm64_const import (UC_ARM64_REG_LR, UC_ARM64_REG_PC, UC_ARM64_REG_SP,
                                 UC_ARM64_REG_X0)

MEM = 0x1000000
STACK = 0x2000000
STATE = 0x3000000
EXIT = 0x4000000
MATRIX = "01627500"
REVIEWED = {**LEAVES, MATRIX: "7a8285eb2425c5ddf51a90176a929ddefc267de492a8cf01e955aec2d18a9e8f"}
ORDERED = {**LEAVES, MATRIX: "8d5f969dc37d9410d4bf834d45668cd0c76569270283476b3ec19dee5998571f"}
SPECIAL = (0x7f800001, 0x7fc06789, 0xffc01234, 0x7f800000, 0xff800000, 0x80000000,
           0x00000000, 0x00000001, 0x7f7fffff, 0x00800000, 0x007fffff, 0x3f800000)
GPRS = ("eax", "ecx", "edx", "ebx", "esp", "ebp", "esi", "edi")
FLAGS = dict(cf=0, zf=6, sf=7, of=11, pf=2, af=4, df=10)
FIELDS = ("ic", "xmm", *GPRS, *FLAGS)


def link(chunks, lib, folder, *, ordered=False):
    if (chunks.parent / "complete").read_text().strip() != ce.CE_SHA256:
        raise ValueError("expected trusted Fold8 CE lift")
    info = pgo.read(lib)
    if info["mode"] != "OFF" or info["thinlto"] or info["opt"] != "2":
        raise ValueError("expected uninstrumented native -O2 archive")
    ndk = archive.toolchain()
    src = ['#define GTA4_USE_LOCAL_MEM 1', '#include "cpu.h"', '#include "cpu_fpu_ext.h"',
           f'uint8_t *g_gta4_mem_base = (uint8_t *){MEM};',
           'const unsigned offsets[] = {' + ', '.join(f'offsetof(CPU, {f})' for f in FIELDS) + '};']
    reviewed = ORDERED if ordered else REVIEWED
    if ordered:
        src.append('#include "lifted_sse.h"')
    locations = locate_leaves(chunks.glob("gta4_chunk_*.c"), reviewed)
    names = ["offsets"]
    for va, sha in reviewed.items():
        original = reviewed_leaf(locations[va].read_text(), va, sha)
        src.append(original.replace(f"L_{va}", f"base_{va}", 1))
        names.extend([f"base_{va}", f"L_{va}"])
    source, elf = folder / "test.c", folder / "test"
    source.write_text("\n".join(src))
    subprocess.run([ndk / "aarch64-linux-android29-clang", *archive.compile_flags(chunks, "2"),
                    "-nostdlib", "-static", "-Wl,--gc-sections,-e," + names[1],
                    *["-Wl,-u," + s for s in names], source, lib, "-o", elf], check=True)
    symbols = subprocess.check_output([ndk / "llvm-nm", "-S", "--defined-only", elf], text=True)
    data = {}
    for line in symbols.splitlines():
        fields = line.split()
        if len(fields) == 4 and fields[3] in names:
            data[fields[3]] = int(fields[0], 16), int(fields[1], 16)
    if set(data) != set(names) or any(data["base_" + v][1] <= data["L_" + v][1] for v in LEAVES):
        raise ValueError("expected the reviewed optimization in every archive leaf")
    return elf.read_bytes(), {n: a for n, (a, _) in data.items()}


def load(blob):
    # Only the small statically linked comparison executable is mapped.
    cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    if blob[:6] != b'\x7fELF\x02\x01' or struct.unpack_from("<HH", blob, 16) != (2, 183):
        raise ValueError("expected a static little-endian AArch64 executable")
    phoff, = struct.unpack_from("<Q", blob, 32)
    step, count = struct.unpack_from("<HH", blob, 54)
    for i in range(count):
        kind, flags, offset, addr, _, size, total = struct.unpack_from("<IIQQQQQ", blob, phoff + i*step)
        if kind == 1 and total:
            base = addr & ~4095
            cpu.mem_map(base, (addr - base + total + 4095) & ~4095,
                        UC_PROT_READ | (UC_PROT_EXEC if flags & 1 else 0))
            cpu.mem_write(addr, blob[offset:offset+size])
    for address, size in [(MEM, 65536), (STACK, 65536), (STATE, 4096)]:
        cpu.mem_map(address, size, UC_PROT_READ | UC_PROT_WRITE)
    return cpu


def intel_matrix(cpu):
    """Apply Intel SDM vol. 1 §4.8.3.5 to scalar SSE in the pinned x86 leaf.

    Unicorn 2.1.4 chooses between two NaNs as for x87. Run every original
    instruction, including the memory read, then resolve a NaN in the old
    destination before the next instruction can consume its result.
    """
    from capstone import Cs, CS_ARCH_X86, CS_MODE_32
    from capstone.x86 import X86_REG_XMM0

    begin = int(MATRIX, 16)
    md = Cs(CS_ARCH_X86, CS_MODE_32)
    md.detail = True
    dest = {}
    for ins in md.disasm(bytes(cpu.mem_read(begin, 1024)), begin):
        if ins.mnemonic == "ret":
            break
        if ins.mnemonic in ("mulss", "addss"):
            index = ins.operands[0].reg - X86_REG_XMM0
            if not 0 <= index < 8:
                raise ValueError("unexpected SSE destination")
            dest[ins.address] = x86_const.UC_X86_REG_XMM0 + index
    if len(dest) != 45 or ins.mnemonic != "ret":
        raise ValueError("unexpected matrix arithmetic")
    pending = None

    def step(uc, pc, size, data):
        nonlocal pending
        if pending is not None:
            reg, expected = pending
            current = uc.reg_read(reg)
            if current & 0x7fffffff <= 0x7f800000 or current >> 32 != expected >> 32:
                raise ValueError("unexpected x86 scalar NaN result")
            uc.reg_write(reg, expected)
            pending = None
        if pc in dest:
            reg = dest[pc]
            old = uc.reg_read(reg)
            if old & 0x7fffffff > 0x7f800000:
                pending = reg, old | 0x00400000

    cpu.hook_add(UC_HOOK_CODE, step, begin=begin, end=ins.address)


def x86_reference(pe_path, offsets, *, ordered=False):
    """Run pinned leaves with the same unaligned, overlapping guest memory."""
    pe, _ = lift.relocate(pe_path.read_bytes())
    code = next(s for s in pe.sections if s.Name.rstrip(b'\0') == b'.text')
    cpu = Uc(UC_ARCH_X86, UC_MODE_32)
    start = lift.BASE + code.VirtualAddress
    raw = bytes(code.get_data())
    cpu.mem_map(start, (len(raw) + 4095) & ~4095, UC_PROT_READ | UC_PROT_EXEC)
    cpu.mem_write(start, raw)
    cpu.mem_map(0, 65536, UC_PROT_READ | UC_PROT_WRITE)
    if ordered:
        intel_matrix(cpu)
        cpu.reg_write(x86_const.UC_X86_REG_MXCSR, 0x1f80)
    saved = cpu.context_save()
    fields = {getattr(x86_const, 'UC_X86_REG_' + f.upper()): (offsets[f], 4) for f in GPRS}
    for i in range(8):
        fields[x86_const.UC_X86_REG_XMM0 + i] = offsets["xmm"] + i * 16, 16

    def invoke(va, regs, memory):
        cpu.context_restore(saved)
        cpu.mem_write(0, bytes(memory))
        flags = sum(regs[offsets[k]] << bit for k, bit in FLAGS.items())
        cpu.reg_write(x86_const.UC_X86_REG_EFLAGS, flags | 2)
        for reg, (off, size) in fields.items():
            cpu.reg_write(reg, int.from_bytes(regs[off:off+size], "little"))
        cpu.emu_start(int(va, 16), EXIT, count=4096)
        if cpu.reg_read(x86_const.UC_X86_REG_EIP) != EXIT:
            raise ValueError(f"{va} did not return on x86")
        # A lifted RET advances guest ESP and returns via LR, leaving CPU.eip alone.
        result = regs.copy()
        for reg, (off, size) in fields.items():
            result[off:off+size] = cpu.reg_read(reg).to_bytes(size, "little")
        flags = cpu.reg_read(x86_const.UC_X86_REG_EFLAGS)
        for k, bit in FLAGS.items():
            # The CE lifter removes dead ADD/SUB ESP arithmetic flags here.
            # Both ARM64 versions must still agree on every CPU byte.
            if ordered and va == MATRIX and k != "df":
                continue
            struct.pack_into("<I", result, offsets[k], (flags >> bit) & 1)
        return result, cpu.mem_read(0, 65536)

    return invoke


def check(blob, symbols, pe=None, *, ordered=False):
    cpu = load(blob)
    data = cpu.mem_read(symbols["offsets"], 4 * len(FIELDS))
    offsets = dict(zip(FIELDS, struct.unpack("<" + "I" * len(FIELDS), data)))
    prefix = offsets["ic"]
    state = STATE + 4096 - prefix  # IC and neighbouring pages inaccessible
    rand = random.Random(2468)
    reference = x86_reference(pe, offsets, ordered=ordered) if pe else None
    # Android reserves x18. AAPCS64 preserves x19..x29, SP and the low 64 bits of v8..v15.
    preserved = [getattr(arm64_const, f"UC_ARM64_REG_X{i}") for i in range(18, 30)]
    preserved += [arm64_const.UC_ARM64_REG_D8 + i for i in range(8)]
    canaries = [(reg, 0x1234fedc00000000 + reg) for reg in preserved]
    for reg, value in canaries:
        cpu.reg_write(reg, value)
    cpu.reg_write(UC_ARM64_REG_SP, STACK + 65536)
    cpu.reg_write(UC_ARM64_REG_X0, state)
    cpu.reg_write(UC_ARM64_REG_LR, EXIT)
    saved = cpu.context_save()

    def invoke(pc):
        cpu.context_restore(saved)
        cpu.mem_write(state, bytes(regs))
        cpu.mem_write(MEM, bytes(memory))
        cpu.mem_write(STACK, bytes(65536))
        cpu.emu_start(pc, EXIT, count=4096)
        if cpu.reg_read(UC_ARM64_REG_PC) != EXIT or cpu.reg_read(UC_ARM64_REG_SP) != STACK + 65536:
            raise ValueError("did not return cleanly")
        if any(cpu.reg_read(reg) != value for reg, value in canaries):
            raise ValueError(f"Android ABI violation at {pc:#x}")
        return cpu.mem_read(state, prefix), cpu.mem_read(MEM, 65536)

    for va in REVIEWED:
        for i in range(512):
            regs = bytearray(rand.randbytes(prefix))
            memory = bytearray(rand.randbytes(65536))
            src, sp = 0x1000 + (i & 15), 0xf000 + (i & 3)
            dst = src + [0x2000, 0, 1, -1, 4, -4, 16, -16][(i >> 4) & 7]
            if i >= 256:
                j = i - 256
                for k in range(128):
                    for addr, index in ((src, k+j), (dst, k+2*j+1), (0x6000, k+j+2)):
                        struct.pack_into("<I", memory, addr + 4*k, SPECIAL[index % len(SPECIAL)])
            struct.pack_into("<I", regs, offsets["ecx"], dst)
            struct.pack_into("<I", regs, offsets["esp"], sp)
            struct.pack_into("<IIII", memory, sp, EXIT, src, src if i & 128 else 0x6000, dst)
            for name in FLAGS:
                struct.pack_into("<I", regs, offsets[name], regs[offsets[name]] & 1)
            actual = invoke(symbols["L_" + va])
            if invoke(symbols["base_" + va]) != actual:
                raise ValueError(f"register or memory mismatch at {va} trial {i}")
            if reference and (va in LEAVES or ordered) and reference(va, regs, memory) != actual:
                raise ValueError(f"x86/ARM64 register or memory mismatch at {va} trial {i}")
    print(f"PASS: NDK ARM64, {len(REVIEWED) * 512} pairs, CPU prefix and 64 KiB memory")
    if reference:
        print(f"PASS: x86 CE vs NDK ARM64, {len(LEAVES) * 512} pairs, all move-only leaves")
        if ordered:
            print(f"PASS: {MATRIX} x86 + Intel NaN selection vs ARM64, 512 GPR/XMM/DF and memory pairs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--chunks", type=Path)
    mode.add_argument("--ordered-chunks", type=Path, help="control lift with --ordered-sse only")
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--pe", type=Path, help="also check the 12 optimized leaves against pinned CE x86")
    args = parser.parse_args()
    ordered = args.ordered_chunks is not None
    if ordered and not args.pe:
        parser.error("--ordered-chunks requires --pe for the independent x86 check")
    chunks = (args.ordered_chunks or args.chunks).resolve()
    with tempfile.TemporaryDirectory() as work:
        check(*link(chunks, args.archive.resolve(), Path(work), ordered=ordered), pe=args.pe, ordered=ordered)
