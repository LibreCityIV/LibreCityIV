"""Compare real lifted SSE instructions with Intel's masked result rules and Unicorn."""
import itertools
from importlib.util import find_spec
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest


def operands(bits):
    sign = 1 << (bits - 1)
    frac = 23 if bits == 32 else 52
    inf = sign - (1 << frac)
    quiet = 1 << (frac - 1)
    values = (0, sign, 1, sign | 1, 1 << frac, inf - 1, inf, sign | inf,
              inf // 2, sign | (inf // 2), inf | 1, sign | inf | 2,
              inf | quiet | 1, sign | inf | quiet | 1, inf | quiet | 9, sign | inf | quiet | 7)
    lanes = 128 // bits
    for i, j in itertools.product(range(len(values)), repeat=2):
        # Mix finite and exceptional lanes, including sNaNs in untouched high lanes.
        a = sum(values[(i + 3*k) % len(values)] << (k * bits) for k in range(lanes))
        b = sum(values[(j + 5*k) % len(values)] << (k * bits) for k in range(lanes))
        yield a, b


def expected(a, b, model, bits, lanes):
    """Only override the known x87-style two-NaN choice in Unicorn 2.1.4.

    Intel SDM vol. 1 section 4.8.3.5 specifies the first NaN for SSE.
    https://cdrdv2-public.intel.com/874241/253665-090-sdm-vol-1.pdf#page=103
    """
    sign = 1 << (bits - 1)
    mask = 2 * sign - 1
    quiet = 1 << (22 if bits == 32 else 51)
    inf = sign - 2 * quiet
    result = a
    for i in range(lanes):
        shift = i * bits
        x, y, actual = ((v >> shift) & mask for v in (a, b, model))
        nans = [v for v in (x, y) if (v & (sign - 1)) > inf]
        if nans:
            target = nans[0] | quiet
            x87 = max(nans, key=lambda v: (v & (sign - 1), -v)) | quiet
            if actual not in (target, x87):
                raise AssertionError(f"unrecognised Unicorn payload {actual:#x} for {x:#x}, {y:#x}")
        elif (actual & (sign - 1)) > inf:
            target = sign | inf | quiet
            if actual != target:
                raise AssertionError(f"unexpected indefinite {actual:#x}")
        else:
            target = actual
        result = (result & ~(mask << shift)) | (target << shift)
    if model >> (bits * lanes) != a >> (bits * lanes):
        raise AssertionError("scalar x86 instruction changed high lanes")
    return result


def programs():
    for op, opcode in (("add", 0x58), ("mul", 0x59), ("sub", 0x5c), ("div", 0x5e)):
        for kind, prefix in (("ss", "f3"), ("sd", "f2"), ("ps", ""), ("pd", "66")):
            bits = 32 if kind[1] == "s" else 64
            lanes = 1 if kind[0] == "s" else 128 // bits
            for modrm in (0xc1, 0x00, 0xc0):  # xmm1, [eax], xmm0 itself
                raw = bytes.fromhex(prefix) + bytes((15, opcode, modrm))
                yield op + kind, raw, bits, lanes
    for bits, prefix in ((32, 0xf3), (64, 0xf2)):
        # A later NaN must never replace an earlier payload or an indefinite
        # result. Include the same register as both operands and a final load.
        for ops in (((0x59, 0xc1), (0x58, 0x00)),
                    ((0x5c, 0xc0), (0x5e, 0xc1), (0x59, 0x00)),
                    ((0x5e, 0x00), (0x58, 0xc1), (0x59, 0xc0), (0x5c, 0x00))):
            yield "chain", b"".join(bytes((prefix, 15, op, src)) for op, src in ops), bits, 1


def samples(name, bits):
    for a, b in operands(bits):
        yield a, b, b
    if name == "chain":
        one = 0x3f800000 if bits == 32 else 0x3ff0000000000000
        # Two rounded operations give zero here. A fused multiply-add does not.
        yield one + 1, one - 2, one | (1 << (bits - 1))
        # 0 * infinity must take precedence over a later independent qNaN.
        inf = 0x7f800000 if bits == 32 else 0x7ff0000000000000
        yield 0, inf, inf | (1 << (22 if bits == 32 else 51)) | 55


def build(inputs, folder, opt):
    import archive
    import register_arm64 as arm
    from tools.lift import gta4_lift

    lf = gta4_lift.GTA4Lifter(None, 0x00D90000, 0x01AEB000)
    code = ['#define GTA4_USE_LOCAL_MEM 1', '#include "cpu.h"', '#include "cpu_fpu_ext.h"',
            '#include "lifted_sse.h"', f'uint8_t *g_gta4_mem_base = (uint8_t *){arm.MEM};',
            'const unsigned offsets[] = {offsetof(CPU, ic), offsetof(CPU, xmm), offsetof(CPU, esp)};']
    names = []
    for i, (name, raw, _, _) in enumerate(inputs):
        va = 0x00D91000 + 0x100 * i
        if name == "chain":
            lf.promote_registers = "precise-chain"
            body = lf.lift_function(b"\x89\xc9" * 16 + raw + b"\xc3", va)
            if body.count("GTA4_UNLIKELY(isnan(") != 1 or body.count("gta4_sse_nan") != len(raw) // 4:
                raise AssertionError(body)
            code.append(body)
            names.append(f"L_{va:08X}")
            continue
        # Also check a two-instruction function that cannot use promoted registers.
        lf.ordered_sse = True
        lf.promote_registers = False
        short = lf.lift_function(raw + b"\xc3", va)
        if f"gta4_sse_{name}(" not in short or "/* local guest registers */" in short:
            raise AssertionError(short)
        # Identity MOVs reach the promotion threshold without changing operands.
        lf.ordered_sse = False
        lf.promote_registers = "precise"
        body = lf.lift_function(b"\x89\xc9" * 16 + raw + b"\xc3", va)
        if f"gta4_sse_{name}(" not in body:
            raise AssertionError(body)
        code.append(body)
        names.append(f"L_{va:08X}")
    source, elf = folder / "test.c", folder / "test.elf"
    source.write_text("\n".join(code))
    ndk = archive.toolchain()
    subprocess.run([ndk / "aarch64-linux-android29-clang", *archive.compile_flags(folder, opt),
                    "-nostdlib", "-static", "-Wl,-e," + names[0], source, "-o", elf], check=True)
    symbols = subprocess.check_output([ndk / "llvm-nm", "--defined-only", elf], text=True)
    addresses = {s[2]: int(s[0], 16) for line in symbols.splitlines() if len(s := line.split()) == 3}
    cpu = arm.load(elf.read_bytes())
    offsets = struct.unpack("<III", cpu.mem_read(addresses["offsets"], 12))
    return cpu, [addresses[n] for n in names], offsets


class OrderedSSE(unittest.TestCase):
    def test_two_nans(self):
        self.assertEqual(expected(0x7f800123, 0xffc00100, 0xffc00100, 32, 1), 0x7fc00123)
        self.assertEqual(expected(0xffc00100, 0x7fc00200, 0x7fc00200, 32, 1), 0xffc00100)

    @unittest.skipUnless(os.environ.get("DW8_PCRECOMP_DIR") and os.environ.get("ANDROID_NDK_HOME")
                         and find_spec("unicorn") and find_spec("capstone") and find_spec("pefile"),
                         "requires pcrecomp, NDK, unicorn, capstone and pefile")
    def test_ndk(self):
        import register_arm64 as arm
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, x86_const as x, arm64_const as h

        inputs = list(programs())
        guest = Uc(UC_ARCH_X86, UC_MODE_32)
        guest.mem_map(0, 0x20000)
        for opt in ("1", "2"):
            with tempfile.TemporaryDirectory() as td:
                host, entries, (size, xmm, esp) = build(inputs, Path(td), opt)
            host.reg_write(h.UC_ARM64_REG_SP, arm.STACK + 65536)
            host.reg_write(h.UC_ARM64_REG_LR, arm.EXIT)
            host.reg_write(h.UC_ARM64_REG_X0, arm.STATE)
            saved = host.context_save()
            total = overrides = 0
            for i, (name, raw, bits, lanes) in enumerate(inputs):
                pc = 0x10000 + 16 * i
                guest.mem_write(pc, raw)
                # The last accessible bytes catch wide reads of scalar operands.
                width = bits * lanes // 8
                addr = 65536 - width
                for a, b, mem in samples(name, bits):
                    src = mem.to_bytes(16, "little")[:width]
                    guest.mem_write(addr, src)
                    guest.reg_write(x.UC_X86_REG_MXCSR, 0x1f80)
                    guest.reg_write(x.UC_X86_REG_EAX, addr)
                    guest.reg_write(x.UC_X86_REG_XMM0, a)
                    guest.reg_write(x.UC_X86_REG_XMM1, b)
                    target = a
                    step = 4 if name == "chain" else len(raw)
                    for j in range(0, len(raw), step):
                        guest.emu_start(pc + j, pc + j + step)
                        model = guest.reg_read(x.UC_X86_REG_XMM0)
                        rhs = {0xc0: target, 0xc1: b, 0x00: mem}[raw[j + step - 1]]
                        target = expected(target, rhs, model, bits, lanes)
                        overrides += target != model
                        guest.reg_write(x.UC_X86_REG_XMM0, target)
                    total += 1

                    regs = bytearray(size)
                    struct.pack_into("<I", regs, 0, addr)
                    regs[xmm:xmm+32] = a.to_bytes(16, "little") + b.to_bytes(16, "little")
                    host.context_restore(saved)
                    host.mem_write(arm.MEM + addr, src)
                    host.mem_write(arm.STATE, bytes(regs))
                    host.emu_start(entries[i], arm.EXIT, count=1024)
                    self.assertEqual(host.reg_read(h.UC_ARM64_REG_PC), arm.EXIT)
                    struct.pack_into("<I", regs, esp, 4)
                    regs[xmm:xmm+16] = target.to_bytes(16, "little")
                    if host.mem_read(arm.STATE, size) != regs or host.mem_read(arm.MEM + addr, width) != src:
                        raise AssertionError(f"-O{opt} {name} {raw.hex()} {a:#x}, {b:#x}, expected {target:#x}")
            print(f"NDK -O{opt}: {total} SSE results, {overrides} Intel/Unicorn differences")


if __name__ == "__main__":
    unittest.main()
