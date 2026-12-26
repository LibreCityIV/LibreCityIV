"""Optional ARM64 profile test, restricted to the synthetic DSO from pgo_probe."""
import struct
import subprocess
import zipfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM
from unicorn.arm64_const import (UC_ARM64_REG_LR, UC_ARM64_REG_PC, UC_ARM64_REG_SP,
                                 UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2)

import pgo


def collect(elf):
    """Run the lifted stub and compiler-rt's memory writer. No Android filesystem."""
    machine = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    base, finish, cpu, output = 0x100000, 0x130000, 0x140000, 0x150000
    machine.mem_map(base, 0x100000)
    for segment in elf.iter_segments(type="PT_LOAD"):
        machine.mem_write(base + segment["p_vaddr"], segment.data())
    for entry in elf.get_section_by_name(".rela.dyn").iter_relocations():
        if entry["r_info_type"] == 1027:  # R_AARCH64_RELATIVE
            machine.mem_write(base + entry["r_offset"], struct.pack("<Q", base + entry["r_addend"]))

    def copy_or_fill(uc, address, size, name):
        dst, src, n = (uc.reg_read(reg) for reg in (UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2))
        data = bytes(uc.mem_read(src, n)) if name == "memcpy" else bytes([src & 255]) * n
        uc.mem_write(dst, data)

    # Only these two libc functions are needed by the in-memory writer.
    symbols = elf.get_section_by_name(".dynsym")
    for i, entry in enumerate(elf.get_section_by_name(".rela.plt").iter_relocations()):
        name = symbols.get_symbol(entry["r_info_sym"]).name
        if name in ("memcpy", "memset"):
            stub = base + 0x20000 + i * 4
            machine.mem_write(stub, bytes.fromhex("c0035fd6"))  # ret
            machine.mem_write(base + entry["r_offset"], struct.pack("<Q", stub))
            machine.hook_add(UC_HOOK_CODE, copy_or_fill, user_data=name, begin=stub, end=stub)

    def call(name, arg=0):
        symbol, = elf.get_section_by_name(".symtab").get_symbol_by_name(name)
        machine.reg_write(UC_ARM64_REG_SP, base + 0xff000)
        machine.reg_write(UC_ARM64_REG_LR, finish)
        machine.reg_write(UC_ARM64_REG_X0, arg)
        machine.emu_start(base + symbol["st_value"], finish, count=100000)
        if machine.reg_read(UC_ARM64_REG_PC) != finish:
            raise ValueError(f"{name} exceeded the instruction budget")
        return machine.reg_read(UC_ARM64_REG_X0)

    call("L_0178922B", cpu)
    length = call("__llvm_profile_get_size_for_buffer")
    if not 0 < length < 4096 or call("__llvm_profile_write_buffer", output):
        raise ValueError("NDK profile writer failed")
    return machine.mem_read(output, length)


def check(root, tools, archive, dso):
    _, key, _ = pgo.config(archive)
    raw = root / f"ce-{key}-1-1.profraw"
    with dso.open("rb") as stream:
        raw.write_bytes(collect(ELFFile(stream)))
    apk = root / "synthetic.zip"
    stripped = root / "stripped.so"
    subprocess.run([tools / "llvm-strip", "--strip-unneeded", "-o", stripped, dso], check=True)
    with zipfile.ZipFile(apk, "w") as package:
        # Same timestamp policy as the APK packager. A filesystem timestamp
        # here would change the recorded training APK on every probe run.
        package.writestr(zipfile.ZipInfo("lib/arm64-v8a/libgta4recomp.so"), stripped.read_bytes())
    profile = root / "android.profdata"
    pgo.merge(tools / "llvm-profdata", archive, profile, [raw], apk=apk)
    print(f"PASS: NDK ARM64, {raw.stat().st_size} bytes, ELF build ID {pgo.read(profile)['build_id']}")
    return profile
