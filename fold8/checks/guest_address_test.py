"""Synthetic field groups. Run directly with --ndk to replay ARM64 in Unicorn."""
import io
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools.lift.guest_address import lower_addresses


def stores(start=0, count=8):
    return [[f"wr32((_r_ebp + 0x{(start + 4*i) & 0xffffffff:08X}u), _r_ebx);"]
            for i in range(count)]


class GuestAddress(unittest.TestCase):
    def test_group(self):
        data = stores(-12)
        out = lower_addresses(data)
        self.assertEqual(len(data), len(out))
        flat = [line for lines in out for line in lines]
        self.assertIn("uint32_t _anchor = _r_ebp - 12u;", flat)
        self.assertIn("if (__builtin_expect(_anchor <= UINT32_MAX - 28u, 1)) {", flat)
        self.assertEqual([line for line in flat if line.startswith("wr32")],
                         [ins[0] for ins in stores(-12)])

    def test_boundaries(self):
        for boundary in (["goto L_01234567;"], ["L_01234567:"], ["call(c);"],
                         ["_r_ebp = (uint32_t)(rd32((_r_ebp)));"],
                         ["if (c->zf) wr32((_r_ebp), _r_ebx);"],
                         ["wr32((_r_ebp), _r_ebx);", "return;"],
                         ["wr32((_r_ebp + 0x10000000u), _r_ebx);"], []):
            seq = stores(4, 4) + [boundary] + stores(20, 4)
            self.assertEqual(lower_addresses(seq), seq)
        self.assertEqual(lower_addresses(stores(0, 1) * 10), stores(0, 1) * 10)


def compile_probe(seq):
    import archive
    from elftools.elf.elffile import ELFFile
    body = "\n".join(line for lines in seq for line in lines)
    src = ('#define GTA4_USE_LOCAL_MEM 1\n#include "cpu.h"\n'
           'void probe(uint8_t *_gta4_m, uint32_t _r_ebp, uint32_t _r_ebx) {\n' + body + '\n}')
    cc = archive.toolchain() / "aarch64-linux-android29-clang"
    out = subprocess.check_output([cc, *archive.compile_flags(ROOT, "2"), "-x", "c",
                                   "-c", "-", "-o", "-"], input=src.encode())
    elf = ELFFile(io.BytesIO(out))
    if elf.get_section_by_name(".rela.text.probe"):
        raise ValueError("expected self-contained ARM64 probe")
    return elf.get_section_by_name(".text.probe").data()


def replay(code, base, start, count):
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
    from unicorn import arm64_const as arm
    mem, entry, end = 1 << 32, 0x10000, 0x11000
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    uc.mem_map(entry, 8192)
    uc.mem_write(entry, code)
    pages = (mem, mem + (1 << 32) - 4096)
    for page in pages:
        uc.mem_map(page, 4096)
    value = 0x76543210
    for reg, data in ((arm.UC_ARM64_REG_X0, mem), (arm.UC_ARM64_REG_X1, base),
                      (arm.UC_ARM64_REG_X2, value), (arm.UC_ARM64_REG_X30, end)):
        uc.reg_write(reg, data)
    trace = []
    uc.hook_add(UC_HOOK_CODE, lambda cpu, pc, size, arg: trace.append(pc))
    uc.emu_start(entry, end, count=1000)
    assert uc.reg_read(arm.UC_ARM64_REG_PC) == end
    expected = bytearray(8192)
    for i in range(count):
        addr = (base + start + 4*i) & 0xffffffff
        at = addr if addr < 4096 else 8192 + addr - (1 << 32)
        expected[at:at+4] = value.to_bytes(4, "little")
    assert b"".join(uc.mem_read(p, 4096) for p in pages) == expected
    return len(trace)


def probe():
    for start in (0, -12):
        for count in (6, 8, 12, 16):
            seq = stores(start, count)
            pair = [compile_probe(s) for s in (seq, lower_addresses(seq))]
            print("offset", start, "count", count, "code bytes", [len(p) for p in pair])
            for base in (0x100, 0, 4, 0xfffffff0, 0xfffffffc, 0xffffff00):
                counts = [replay(p, base, start, count) for p in pair]
                print(hex(base), *counts)


if __name__ == "__main__":
    if sys.argv[1:] == ["--ndk"]:
        probe()
    else:
        unittest.main()
