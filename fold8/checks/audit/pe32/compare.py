"""Compare the synthetic x86 and NDK leaves in Unicorn. Any gap returns 1."""
import argparse
from pathlib import Path
import struct

import lief
from unicorn import (Uc, UC_ARCH_ARM64, UC_ARCH_X86, UC_MODE_ARM, UC_MODE_32,
                     UC_PROT_EXEC, UC_PROT_READ, UC_PROT_WRITE, arm64_const as a, x86_const as x)

from translate import BASE, CASES, MEM, START, read_pe

STACK, STATE, EXIT, TLS = 0x2000000, 0x3000000, 0x4000000, 0x5000000
GPRS = ("eax", "ecx", "edx", "ebx", "esp", "ebp", "esi", "edi")
REGS = [getattr(x, "UC_X86_REG_" + reg.upper()) for reg in GPRS]
XMM = [x.UC_X86_REG_XMM0, x.UC_X86_REG_XMM1]
PREFIX = {"ce": "L_", "xrc": "xf_", "swarc": "sf_"}


def vectors(name):
    edges = [0, 1, 0xffffffff, 0xffffe000, 0x7fffffff, 0x80000000, 0x7fffe000, 0x12345678]
    for i in range(32):
        regs = (edges[i // 4], (0x9e3779b9 * i) & 0xffffffff, 8192, edges[(i + 3) % 8],
                32768, 0x11002200, 0xabcd1234, 123)
        flags, cw = 0x202 | (i & 1), 0x37f if i & 2 else 0x27f
        xmm = struct.pack("<8f", 1.5, i - 12.25, -4., -0., i / 2 - 8, -1.25, 4., 0.)
        if name == "sse42_cmp":
            xmm = struct.pack("<16s16s", b"AB", b"c" * i + b"A")
        mem = bytearray(65536)
        struct.pack_into("<I", mem, regs[4], EXIT)
        struct.pack_into("<I", mem, regs[2], 0x34951f00 + i)
        if name in ("x87_precision", "x87_range"):
            # A missing FISTP must differ even when the correct integer is zero.
            value = 2.**53 if name == "x87_precision" else 2.**1023
            struct.pack_into("<dI", mem, regs[2], value, 0xa5a5a5a5)
        yield regs, flags, cw, xmm, bytes(mem)


def reference(pe):
    cpu = Uc(UC_ARCH_X86, UC_MODE_32)
    cpu.mem_map(0, 65536, UC_PROT_READ | UC_PROT_WRITE)
    cpu.mem_map(START, 4096, UC_PROT_READ | UC_PROT_EXEC)
    for va, (_, code) in CASES.items():
        cpu.mem_write(va, pe.get_data(va - BASE, len(code)))
    saved = cpu.context_save()

    def run(va, regs, flags, cw, xmm, mem):
        cpu.context_restore(saved)
        cpu.mem_write(0, mem)
        for reg, value in zip(REGS, regs):
            cpu.reg_write(reg, value)
        for i, reg in enumerate(XMM):
            cpu.reg_write(reg, int.from_bytes(xmm[16*i:16*i+16], "little"))
        cpu.reg_write(x.UC_X86_REG_EFLAGS, flags)
        cpu.reg_write(x.UC_X86_REG_MXCSR, 0x1f80)
        cpu.reg_write(x.UC_X86_REG_FPCW, cw)
        cpu.emu_start(va, EXIT, count=40)
        if cpu.reg_read(x.UC_X86_REG_EIP) != EXIT:
            raise ValueError(f"x86: no return at {va:#x}")
        name = CASES[va][0]
        if name in ("x87_precision", "x87_range"):
            result, = struct.unpack("<I", cpu.mem_read(regs[2] + 8, 4))
            if result != (2 if name == "x87_range" else int(cw == 0x37f)):
                raise ValueError(f"x86 reference disagrees with Intel SDM: {name}")
        return (tuple(cpu.reg_read(r) for r in REGS),
                b"".join(cpu.reg_read(r).to_bytes(16, "little") for r in XMM),
                cpu.mem_read(0, 65536))

    return run


def translated(folder, tool):
    # The probe is a static ELF, with one small TLS block for SwARc's SoftFloat.
    elf = lief.ELF.parse(str(folder / f"{tool}.elf"))
    if (not elf or elf.header.file_type != lief.ELF.Header.FILE_TYPE.EXEC or
            elf.header.machine_type != lief.ELF.ARCH.AARCH64):
        raise ValueError("expected the statically linked AArch64 probe")
    cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    tls = b""
    for seg in elf.segments:
        if seg.type == lief.ELF.Segment.TYPE.LOAD:
            va = seg.virtual_address
            page = va & ~4095
            perm = UC_PROT_READ | (UC_PROT_EXEC if seg.has(lief.ELF.Segment.FLAGS.X) else 0)
            cpu.mem_map(page, (va - page + seg.virtual_size + 4095) & ~4095, perm)
            cpu.mem_write(va, bytes(seg.content))
        elif seg.type == lief.ELF.Segment.TYPE.TLS:
            if seg.alignment != 1 or seg.virtual_size != 4:
                raise ValueError("unexpected SoftFloat TLS layout")
            tls = bytes(seg.content).ljust(4, b"\0")
    if bool(tls) != (tool == "swarc"):
        raise ValueError("unexpected presence or absence of TLS")
    for addr, size in [(MEM, 65536), (STACK, 65536), (STATE, 4096), (TLS, 4096)]:
        cpu.mem_map(addr, size, UC_PROT_READ | UC_PROT_WRITE)
    cpu.reg_write(a.UC_ARM64_REG_TPIDR_EL0, TLS)
    cpu.reg_write(a.UC_ARM64_REG_SP, STACK + 65536)
    cpu.reg_write(a.UC_ARM64_REG_LR, EXIT)
    cpu.reg_write(a.UC_ARM64_REG_X0, STATE)
    saved = cpu.context_save()
    esp, ef, fcw, xo, mxcsr, empty = struct.unpack("<6I", cpu.mem_read(elf.get_symbol("offsets").value, 24))
    stride = esp // 4
    entries = {}
    for va in CASES:
        symbol = elf.get_symbol(PREFIX[tool] + (f"{va:08x}" if tool == "xrc" else f"{va:08X}"))
        if symbol and symbol.value:
            entries[va] = symbol.value

    def run(va, regs, flags, cw, xmm, mem):
        cpu.context_restore(saved)
        state = bytearray(4096)
        for i, value in enumerate(regs):
            struct.pack_into("<I", state, i * stride, value)
        state[xo:xo+32] = xmm
        if tool == "ce":
            struct.pack_into("<I", state, ef, flags & 1)
            struct.pack_into("<H", state, fcw, cw ^ 0x27f)  # MXCSR xor stays 0
        else:
            for offset, value in [(ef, flags), (fcw, cw), (mxcsr, 0x1f80)]:
                struct.pack_into("<I", state, offset, value)
        if tls:
            state[empty] = 0xff
            cpu.mem_write(TLS + 16, tls)  # static AArch64 ELF: two pointer-sized TCB slots
        cpu.mem_write(MEM, mem)
        cpu.mem_write(STACK, bytes(65536))
        cpu.mem_write(STATE, bytes(state))
        cpu.emu_start(entries[va], EXIT, count=8192)
        if cpu.reg_read(a.UC_ARM64_REG_PC) != EXIT:
            raise ValueError(f"{tool}: no return at {va:#x}")
        state = cpu.mem_read(STATE, 4096)
        return (tuple(struct.unpack_from("<I", state, i * stride)[0] for i in range(8)),
                bytes(state[xo:xo+32]), cpu.mem_read(MEM, 65536))

    return entries, run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("tools", choices=PREFIX, nargs="+")
    args = parser.parse_args()
    x86 = reference(read_pe(args.folder / "sample.exe"))
    failed = False
    for tool in args.tools:
        entries, run = translated(args.folder, tool)
        total = bad = 0
        for va, (name, _) in CASES.items():
            if va not in entries:
                print(tool, name, "NO IMPLEMENTATION")
                continue
            for i, case in enumerate(vectors(name)):
                expected, actual = x86(va, *case), run(va, *case)
                total += 1
                if actual != expected:
                    bad += 1
                    fields = [f"{k}={e:#x}/{v:#x}" for k, e, v in zip(GPRS, expected[0], actual[0]) if e != v]
                    for k, ref, got in zip(("xmm", "mem"), expected[1:], actual[1:]):
                        if ref != got:
                            pos = next(j for j, (e, v) in enumerate(zip(ref, got)) if e != v) & ~3
                            fields.append(f"{k}[{pos:#x}]={ref[pos:pos+4].hex()}/{got[pos:pos+4].hex()}")
                    print(tool, name, i, f"CF={case[1]&1} CW={case[2]:#x}", *fields)
        print(f"{tool}: functions={len(entries)}/{len(CASES)} compared={total} mismatches={bad}")
        failed |= bool(bad or len(entries) != len(CASES))
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
