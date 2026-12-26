"""Replay selected lifted functions of the unstripped CE ELF in Unicorn.

Only self-contained paths are supported. No Android imports or native execution.
All ELF addresses are RVAs, guest pointers are translated through MEM.
"""
from functools import lru_cache
import json
from pathlib import Path
import struct

import ce_cases as ce


MEM = 0x100000000
CPU = 0x200000000
SP = CPU + 0x100000
RETURN_NATIVE = 0x300000000


def _page_end(n):
    return (n + 4095) & ~4095


@lru_cache(maxsize=3)
def _read_elf(lib, mtime_ns, size, probe=False):
    from elftools.elf.elffile import ELFFile

    refs = Path(__file__).resolve().parents[1] / "evidence/integrated-apks.json"
    ids = {v["build_id"]: k for k, v in json.loads(refs.read_text()).items()
           if k in ("previous", "off", "use")}
    with lib.open("rb") as src:
        elf = ELFFile(src)
        if elf.header.e_machine != "EM_AARCH64" or not elf.little_endian:
            raise ValueError("expected an Android ARM64 library")
        notes = elf.get_section_by_name(".note.gnu.build-id")
        version = ids.get(next(notes.iter_notes())["n_desc"]) if notes else None
        symtab = elf.get_section_by_name(".symtab")
        if (not version and not probe) or not symtab:
            raise ValueError("expected unstripped previous, off or use library")
        syms = {s.name: (s.entry.st_value, s.entry.st_size) for s in symtab.iter_symbols()
                if s.name == "g_gta4_mem_base" or s.name.startswith("L_")}
        if "g_gta4_mem_base" not in syms:
            raise ValueError("missing guest memory base")
        loads = [(s.header.p_vaddr, s.header.p_memsz, s.header.p_flags, s.data())
                 for s in elf.iter_segments() if s.header.p_type == "PT_LOAD"]
        # A load bias of zero leaves local code/data pointers at ELF RVAs.
        section = elf.get_section_by_name(".rela.dyn")
        relocs = [(r.entry.r_offset, struct.pack("<Q", r.entry.r_addend))
                  for r in (section.iter_relocations() if section else ())
                  if r.entry.r_info_type == 1027]  # R_AARCH64_RELATIVE
    return version, syms, loads, relocs


def _library(lib):
    path = Path(lib).resolve()
    stat = path.stat()
    return _read_elf(path, stat.st_mtime_ns, stat.st_size)


def run(case, image: bytes, lib: Path, *, probe=False, flat=False):
    """Return dynamic instruction words and Unicorn data accesses for one call."""
    from unicorn import (Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE,
                         UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ,
                         UC_PROT_READ, UC_PROT_WRITE, UC_PROT_EXEC)
    from unicorn import arm64_const as arm

    if probe:
        _, syms, loads, relocs = _read_elf(lib, lib.stat().st_mtime_ns, lib.stat().st_size, True)
    else:
        _, syms, loads, relocs = _library(lib)
    entry, _ = syms[f"L_{case['va']:08X}"]
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    rw = UC_PROT_READ | UC_PROT_WRITE
    for addr, size, flags, data in loads:
        start = addr & ~4095
        perms = UC_PROT_READ | (UC_PROT_WRITE if flags & 2 else 0)
        uc.mem_map(start, _page_end(addr + size) - start, perms | (UC_PROT_EXEC if flags & 1 else 0))
        uc.mem_write(addr, data)
    for addr, target in relocs:
        uc.mem_write(addr, target)
    if flat and not probe:
        raise ValueError("identity mapping only for the isolated experiment")
    bias = 0 if flat else MEM
    uc.mem_write(syms["g_gta4_mem_base"][0], struct.pack("<Q", bias))
    uc.mem_map(bias + ce.BASE, _page_end(len(image)), rw)
    uc.mem_write(bias + ce.BASE, image)
    uc.mem_map(bias + ce.DATA, 0x100000, rw)
    uc.mem_map(bias + (ce.ESP & ~4095), 4096, rw)
    for addr, data in case["mem"].items():
        uc.mem_write(bias + addr, data)
    uc.mem_write(bias + ce.ESP, ce._words(ce.RETURN, *case["args"]))
    uc.mem_map(CPU, 0x41000, rw)
    uc.mem_map(SP - 0x10000, 0x10000, rw)
    uc.mem_map(RETURN_NATIVE, 4096, UC_PROT_EXEC)
    # runtime/core/cpu.h. Use an x87 control word of 0x037f as in the x86 reference.
    uc.mem_write(CPU, ce._words(0, case["ecx"], case.get("edx", 0), 0, ce.ESP))
    uc.mem_write(CPU + 0x118, struct.pack("<H", 0x037f ^ 0x027f))
    uc.reg_write(arm.UC_ARM64_REG_X0, CPU)
    uc.reg_write(arm.UC_ARM64_REG_X30, RETURN_NATIVE)
    uc.reg_write(arm.UC_ARM64_REG_SP, SP)
    trace = []

    def instruction(emulator, pc, size, _):
        word = int.from_bytes(emulator.mem_read(pc, 4), "little")
        trace.append((pc, word, []))

    def memory(emulator, kind, addr, size, value, _):
        trace[-1][2].append(("r" if kind == UC_MEM_READ else "w", addr, size))

    uc.hook_add(UC_HOOK_CODE, instruction)
    uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, memory)
    uc.emu_start(entry, RETURN_NATIVE, count=100000)
    if (uc.reg_read(arm.UC_ARM64_REG_PC) != RETURN_NATIVE or
            uc.reg_read(arm.UC_ARM64_REG_SP) != SP):
        raise ValueError(f"{case['name']} did not return normally")
    answer = dict(eax=int.from_bytes(uc.mem_read(CPU, 4), "little"),
                  esp=int.from_bytes(uc.mem_read(CPU + 16, 4), "little"),
                  out=[bytes(uc.mem_read(bias + a, n)) for a, n in case["out"]],
                  count=len(trace), path=[pc for pc, _, _ in trace], trace=trace,
                  state=bytes(uc.mem_read(CPU, 0x120)),
                  scratch=bytes(uc.mem_read(bias + (ce.ESP & ~4095), 4096)))
    answer.update(ce.snapshot(uc, bias, struct.unpack("<8I", uc.mem_read(CPU, 32)),
                              (int.from_bytes(uc.mem_read(CPU + 0x90 + 16*i, 16), "little")
                               for i in range(8))))
    if case["va"] in (0x01029970, 0x00D9E1A0):
        top = int.from_bytes(uc.mem_read(CPU + 0x80, 4), "little")
        if top != 7:
            raise ValueError("unexpected x87 depth")
        answer["st0"], = struct.unpack("<d", uc.mem_read(CPU + 0x40 + 8 * top, 8))
    return answer


def overlap(lib: Path, samples: Path, runs: dict[int, list[int]]):
    """Count a6 top-PC samples on the union of synthetic paths for each symbol.

    runs maps an x86 entry VA to the concatenated previous-ELF paths for its
    different inputs. Called functions are excluded by symbol extent.
    """
    import host_samples

    version, syms, _, _ = _library(lib)
    if version != "previous":
        raise ValueError("a6 samples require the previous library")
    paths = {f"L_{va:08X}": set(pcs) for va, pcs in runs.items()}
    for name, pcs in paths.items():
        if syms[name][0] not in pcs:
            raise ValueError(f"missing sampled entry {name}")
    counts = {name: [0, 0] for name in paths}
    meta = {}
    n = 0
    with Path(samples).open(encoding="utf-8") as src:
        for n, (row, _) in enumerate(host_samples.samples(src, meta), 1):
            name = row["symbol"]
            if name not in counts:
                continue
            library, pc = host_samples.frame(row)
            lo, size = syms[name]
            if library != host_samples.GAME or not lo <= pc < lo + size or pc % 4:
                raise ValueError("sample and library disagree")
            counts[name][0] += int(pc in paths[name])
            counts[name][1] += 1
    if n != 87222 or meta.get("event_type") != host_samples.EVENT:
        raise ValueError("not the a6 report")
    return {name: tuple(pair) for name, pair in counts.items()}
