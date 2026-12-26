"""Generate private FEXCore dumps from CE, replay their ARM64 instructions."""
import hashlib
from pathlib import Path
import struct
import subprocess
import ce_cases as ce
from ce import CE_SHA256, ROOT


FRAME = 0x50000000
STACK = FRAME + 0x20000
CALLRET = FRAME + 0x30000
END = FRAME + 0x40000
L1 = FRAME + 0x100000
L1_MASK = 0xffff


def read_image(exe):
    import pefile
    data = Path(exe).read_bytes()
    if hashlib.sha256(data).hexdigest() != CE_SHA256:
        raise ValueError("unexpected CE executable")
    pe = pefile.PE(data=data, fast_load=True)
    pe.relocate_image(ce.BASE)
    return pe.get_memory_mapped_image()


def targets(image, path):
    from capstone import Cs, CS_ARCH_X86, CS_MODE_32
    decoder = Cs(CS_ARCH_X86, CS_MODE_32)
    result = {path[0]: None}
    for prev, pc in zip(path, path[1:]):
        if 0 < pc - prev <= 15:
            off = prev - ce.BASE
            op = next(decoder.disasm(image[off:off+15], prev))
            if op.size == pc - prev and not op.mnemonic.startswith(('call', 'j', 'ret')):
                continue
        result[pc] = None
    return list(result)


def generate(exe, work, command):
    if work.resolve().is_relative_to(ROOT) or not command:
        raise ValueError("use a dedicated external directory and a ce_fex command")
    image = read_image(exe)
    work.mkdir(parents=True, exist_ok=True)
    if (work / "image").exists() and (work / "image").read_bytes() != image:
        raise ValueError("different image already exists")
    (work / "image").write_bytes(image)
    for case in ce.cases():
        ref = ce.reference(case, image)
        entries = [f"{va:x}" for va in targets(image, ref["path"])]
        for mode in ("1:1", "0:1", "1:0"):
            name = case["name"] + "-" + mode.replace(":", "") + ".bin"
            print(name, len(entries), flush=True)
            subprocess.run([*command, "image", name, mode, *entries], cwd=work, check=True)


def read_dump(file):
    with open(file, "rb") as stream:
        def line():
            return tuple(map(int, stream.readline().split()))
        rev, mode, *meta = stream.readline().decode("ascii").split()
        if rev != "9e48af4" or not Path(file).stem.endswith("-" + mode):
            raise ValueError("wrong FEX revision or mode")
        n, m, fcw, mxcsr, top, mm = map(int, meta)
        entries = dict(line() for _ in range(n))
        blocks = {}
        for _ in range(m):
            addr, size = line()
            data = stream.read(size)
            if len(data) != size:
                raise ValueError("short block")
            blocks[addr] = data
        if stream.read(1) or len(entries) != n or len(blocks) != m:
            raise ValueError("bad dump")
    return entries, blocks, fcw, mxcsr, top, mm


def run(case, image, dump):
    from unicorn import (Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ,
                         UC_HOOK_MEM_WRITE, UC_MEM_READ, UC_PROT_READ, UC_PROT_WRITE, UC_PROT_EXEC)
    from unicorn import arm64_const as arm
    entries, blocks, fcw, mxcsr, top, mm = read_dump(dump)
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    uc.ctl_set_cpu_model(arm.UC_CPU_ARM64_MAX)
    rw = UC_PROT_READ | UC_PROT_WRITE
    uc.mem_map(ce.BASE, (len(image) + 4095) & ~4095, rw)
    uc.mem_write(ce.BASE, image)
    uc.mem_map(ce.DATA, 0x100000, rw)
    uc.mem_map(ce.ESP & ~4095, 4096, rw)
    for addr, data in case["mem"].items():
        uc.mem_write(addr, data)
    uc.mem_write(ce.ESP, ce._words(ce.RETURN, *case["args"]))
    uc.mem_map(FRAME, 0x40000, rw)
    uc.mem_map(END, 4096, UC_PROT_EXEC)
    uc.mem_map(L1, (L1_MASK + 1) * 16, rw)
    uc.mem_write(FRAME + fcw, struct.pack("<H", 0x37f))
    uc.mem_write(FRAME + mxcsr, struct.pack("<I", 0x1f80))
    uc.mem_write(FRAME+160, struct.pack("<QQ", L1, L1_MASK << 4))
    if len({guest & L1_MASK for guest in entries}) != len(entries):
        raise ValueError("L1 collision in selected targets")
    for guest, host in entries.items():
        uc.mem_write(L1 + ((guest & L1_MASK) << 4), struct.pack("<QQ", host, guest))
    # Seed a warm caller with a matching return address, as in BranchOps.cpp.
    uc.mem_write(CALLRET, struct.pack("<QQ", ce.RETURN, END))
    pages = set()
    for addr, data in blocks.items():
        for page in range(addr & ~4095, addr + len(data), 4096):
            if page not in pages:
                uc.mem_map(page, 4096, UC_PROT_READ | UC_PROT_EXEC)
                pages.add(page)
        uc.mem_write(addr, data)
    for reg, value in [(7, case["ecx"]), (5, case.get("edx", 0)), (8, ce.ESP),
                       (25, CALLRET), (26, 1), (28, FRAME)]:
        uc.reg_write(arm.UC_ARM64_REG_X0 + reg, value)
    uc.reg_write(arm.UC_ARM64_REG_NZCV, 1 << 29)
    uc.reg_write(arm.UC_ARM64_REG_SP, STACK)
    trace = []

    def step(cpu, pc, size, _):
        trace.append((pc, int.from_bytes(cpu.mem_read(pc, 4), "little"), []))

    def memory(cpu, kind, addr, size, value, _):
        trace[-1][2].append(("r" if kind == UC_MEM_READ else "w", addr, size))

    uc.hook_add(UC_HOOK_CODE, step)
    uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, memory)
    try:
        uc.emu_start(entries[case["va"]], END, count=100000)
    except Exception as e:
        raise RuntimeError(f"{case['name']} at {uc.reg_read(arm.UC_ARM64_REG_PC):x} "
                           f"after {len(trace)} steps {trace[-6:]}") from e
    if (uc.reg_read(arm.UC_ARM64_REG_PC) != END or uc.reg_read(arm.UC_ARM64_REG_SP) != STACK or
            uc.reg_read(arm.UC_ARM64_REG_X25) != CALLRET+16):
        raise ValueError("bad return")
    answer = dict(eax=uc.reg_read(arm.UC_ARM64_REG_W4), esp=uc.reg_read(arm.UC_ARM64_REG_W8),
                  out=[bytes(uc.mem_read(a, n)) for a, n in case["out"]], count=len(trace), trace=trace)
    answer.update(ce.snapshot(uc, 0, (uc.reg_read(arm.UC_ARM64_REG_W0+i)
                                      for i in (4, 7, 5, 6, 8, 9, 10, 11)),
                              (uc.reg_read(arm.UC_ARM64_REG_Q16+i) for i in range(8))))
    if case["va"] in (0x01029970, 0x00D9E1A0):
        slot = uc.mem_read(FRAME + top, 1)[0]
        if slot != 7:
            raise ValueError("unexpected ST0 index")
        answer["st0"], = struct.unpack("<d", uc.mem_read(FRAME + mm + slot * 16, 8))
    return answer


if __name__ == "__main__":
    import sys
    generate(sys.argv[1], Path(sys.argv[2]), sys.argv[3:])
