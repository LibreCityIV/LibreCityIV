"""Cross-check Fold8 guest memory against independent pefile metadata. macOS, Clang."""
import argparse
import ctypes as c
import os
from pathlib import Path
import struct
import subprocess
import tempfile

import ce


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def build(out):
    core = ce.ROOT / "runtime/core"
    sources = [core / f"{stem}.c" for stem in ("mem", "tls_seh", "dispatch", "pe_loader")]
    lib = out / "probe.dylib"
    subprocess.run(["clang", "-O1", "-std=c11", "-Wall", "-Werror", "-DGTA4_FOLD8_CE=1",
                    "-I", core, ce.HERE / "loader.c", *sources, "-dynamiclib",
                    "-o", lib], check=True)
    return c.CDLL(str(lib))


def negative_tests(runtime, data, pe):
    """Use a private bytearray, never modify the source file."""
    buf = bytearray(data)
    local = (c.c_uint8 * len(buf)).from_buffer(buf)
    load = runtime.gta4_pe_load_from_memory
    load.argtypes = [c.c_void_p, c.c_size_t, c.c_void_p]
    require(load(local, len(buf) - 1, None) == -1, "truncated input accepted")
    dirs = pe.OPTIONAL_HEADER.DATA_DIRECTORY
    reloc = pe.get_offset_from_rva(dirs[5].VirtualAddress)
    imports = pe.get_offset_from_rva(dirs[1].VirtualAddress)
    cases = (
        (pe.OPTIONAL_HEADER.get_field_absolute_offset("ImageBase"), 0),
        (pe.sections[-1].get_field_absolute_offset("VirtualAddress"), 0xFFFFF000),
        (pe.sections[0].get_field_absolute_offset("PointerToRawData"), len(buf)),
        (reloc + 4, 0), (reloc + 4, 0xFFFFFFFC), (reloc + 8, 0xF000),
        (dirs[9].get_file_offset(), 0), (dirs[10].get_file_offset(), 0),
        (imports, 0), (imports + 12, 0), (imports + 16, 0),
    )
    for offset, value in cases:
        struct.pack_into("<I", buf, offset, value)
        require(load(local, len(buf), None) == -1, f"invalid metadata accepted at offset {offset}")
        buf[offset:offset + 4] = data[offset:offset + 4]
    print(f"PASS: {len(cases) + 1} expected CE rejections", flush=True)


def check_gaps(guest, pe):
    """Audit the two ranges absent in the original published CFG."""
    import capstone
    start, end = 0x002C19F0, 0x002C2341
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    md.detail = True
    insns = list(md.disasm(c.string_at(guest + start, end - start), start))
    require(len(insns) == 591 and insns[-1].address + insns[-1].size == end, "CE range changed")
    for lo, hi in [(0x002C1A9C, 0x002C1AB8), (0x002C1AC5, 0x002C1AE1)]:
        before = next(i for i in insns if i.address + i.size == lo)
        body = [i for i in insns if lo <= i.address < hi]
        require(before.mnemonic == "jne" and
                [i.mnemonic for i in body] == ["cmp", "jne", "mov", "jmp"],
                "unexpected CE fallthrough")
        for jump in (body[1], body[3]):
            require(jump.operands[0].type == capstone.x86.X86_OP_IMM and
                    jump.operands[0].imm == 0x002C228B, "unexpected CE branch target")
        fixups = sum(lo <= e.rva < hi for block in pe.DIRECTORY_ENTRY_BASERELOC
                     for e in block.entries if e.type == 3)
        require(fixups == 2, "unexpected CE gap relocations")
    print("PASS: CE 0x002C19F0 includes two 28-byte fallthroughs and four fixups")


def check_memory(runtime, path, pe, reference):
    register = runtime.probe_import
    register.argtypes = [c.c_char_p, c.c_char_p]
    register.restype = c.c_uint32
    disk = pe.OPTIONAL_HEADER.ImageBase
    slots = {}
    for desc in pe.DIRECTORY_ENTRY_IMPORT:
        for item in desc.imports:
            # pefile can supply symbolic aliases even when the file uses an ordinal.
            name = f"Ordinal_{item.ordinal}".encode() if item.import_by_ordinal else item.name
            slots[item.address - disk] = register(desc.dll, name)
    require(len(slots) == 329 and len(set(slots.values())) == 329, "import registry mismatch")
    require(runtime.probe_load(os.fsencode(path)) == 0, "native loader probe failed")
    guest = c.c_void_p.in_dll(runtime, "g_gta4_mem_base").value + reference

    def word(rva):
        return c.c_uint32.from_address(guest + rva).value

    require(word(pe.OPTIONAL_HEADER.get_field_absolute_offset("ImageBase")) == reference,
            "guest header base mismatch")
    for rva, thunk in slots.items():
        require(word(rva) == thunk, f"wrong IAT slot at {rva:#x}")
    image = pe.get_memory_mapped_image()
    count = 0
    for block in pe.DIRECTORY_ENTRY_BASERELOC:
        for entry in block.entries:
            if entry.type == 3:
                initial, = struct.unpack_from("<I", image, entry.rva)
                require(word(entry.rva) == initial - disk + reference,
                        f"wrong relocation at {entry.rva:#x}")
                count += 1
    require(count == 291_922, "incomplete relocation coverage")
    print(f"PASS: {count} HIGHLOW values and {len(slots)} distinct IAT bindings", flush=True)
    check_gaps(guest, pe)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    path = parser.parse_args().exe
    report = ce.check_exe(path)
    require(report["ok"], report.get("error"))
    import pefile
    data = path.read_bytes()
    pe = pefile.PE(data=data, fast_load=True)
    pe.parse_data_directories(directories=[1, 5])
    with tempfile.TemporaryDirectory(prefix="fold8-loader-") as directory:
        runtime = build(Path(directory))
        for name in ("gta4_mem_init", "gta4_tls_init", "gta4_dispatch_init"):
            require(getattr(runtime, name)() == 0, f"{name} failed")
        negative_tests(runtime, data, pe)
        check_memory(runtime, path, pe, int(report["reference_base"], 16))
        runtime.gta4_dispatch_shutdown()
        runtime.gta4_tls_shutdown()
        runtime.gta4_mem_shutdown()
    require(path.read_bytes() == data, "source changed during probe")


if __name__ == "__main__":
    main()
