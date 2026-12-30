"""Synthetic inputs for CE machine-code comparisons. No game bytes on disk."""
import hashlib
import math
import struct


BASE = 0x00D90000
DATA = 0x03000000
ESP = 0x03200800
RETURN = 0x04000000


def _floats(*values):
    return struct.pack(f"<{len(values)}f", *values)


def _words(*values):
    return struct.pack(f"<{len(values)}I", *values)


def cases():
    """Use simple, exactly representable inputs, with a fresh address space per case."""
    a, b, c, d, e, f, g = (DATA + i * 0x1000 for i in range(7))
    result = []

    def add(name, va, ecx, args, mem, out, eax=True, edx=0):
        result.append(dict(name=name, va=va, ecx=ecx, args=args, mem=mem,
                           out=out, eax=eax, edx=edx))

    scale = _floats(0.5, 2, 0.25)
    bias = _floats(4, -1, 8)
    left = _floats(3, -2, 5)
    right = _floats(1, 4, -3)
    add("unpack", 0x010BFF30, a, [b, c],
        {a + 0x90: scale, a + 0xA0: bias, c: struct.pack("<3h", -12, 9, 2)},
        [(b, 12)])
    # Both x87 return values are first rounded to float32 on the guest stack.
    add("interpolate", 0x01029970, a, [0, 0x3E800000, b],
        {a + 0x14: _floats(0.5, -2), b: struct.pack("<2q", 8, 24)},
        [(ESP + 12, 4)])
    add("dot", 0x00D9E1A0, a, [b], {a: left, b: right}, [(ESP + 4, 4)])
    add("negate", 0x00DC0550, a, [b], {a: left}, [(b, 12)])
    add("extract", 0x00DD5960, a, [], {a + 0x28: _words(0xABCDFF01)}, [])
    add("remove", 0x011A83F0, a, [1],
        {a: _words(4) + _words(*range(1, 80))}, [(a, 0x140)])
    add("subtract", 0x00DC0510, a, [b, c], {b: left, c: right}, [(a, 12)])
    add("matrix", 0x00DC0720, 0, [a, b],
        {a: b"\x7f" * 64, b: _floats(*range(1, 17))}, [(a, 64)])
    add("ret4", 0x00D91700, 0, [1], {}, [])

    # 16 signed ADPCM nibbles exercise both halves of each byte and both signs.
    add("adpcm", 0x01227440, a, [b, c, 0, 8],
        {a: struct.pack("<hB", 200, 8), c: bytes.fromhex("1032547698badcfe")},
        [(a, 3), (b, 32)])
    add("plane", 0x011A94D0, 0, [a, b, c, d],
        {a: _floats(0, 0, 1), b: _floats(1, 0, 1),
         c: _floats(0, 1, 1), d: _floats(0, 0, 2)}, [])

    # Two quantized vertices. The extra support-data list at +0xec is empty.
    shape = {a + 4: _words(5), a + 0x90: _floats(1, 1, 1),
             a + 0xB0: _words(b), a + 0xC8: _words(2),
             a + 0xE0: _words(b, b), b: struct.pack("<6h", 1, 2, 3, -1, 0, 0)}
    add("support", 0x01153270, a, [c, d, e],
        {**shape, d: _floats(-1, 0, 0)}, [(c, 16), (e, 4)])

    # One extra 48-byte support record, with a non-parallel unit axis.
    extra = {a + 0xE0: _words(b, b + 0x100), a + 0xEC: _words(1),
             b + 0x100: _floats(0, 0, 0, 0, 0, 1, 0, 0, 2) + _words(0, 1, 0)}
    add("support_extra", 0x01153270, a, [c, d, e],
        {**shape, **extra, d: _floats(-1, 0, 0)}, [(c, 16), (e, 4)])

    axes = _floats(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)
    add("overlap", 0x01007C90, a, [c, d, e, f, g],
        {a: _floats(0, 0, 0), b: _floats(1, 0, 0), c: _floats(0, 1, 0),
         d: _floats(0, 0, 1), e: _floats(0, 0, 0), f: axes, g: _floats(2, 2, 2)},
        [], edx=b)
    # A vertex pair and a point, with both a quick exit and a multi-step search.
    base = {**shape, c + 0x10: _floats(1, 0, 0), c + 0x24: _words(e, a, f)}
    identity = axes + _floats(0, 0, 0, 1)
    add("gjk", 0x01199040, c, [d, g],
        {**base, d: axes + _floats(4, 0, 0, 1) + identity},
        [(c, 0x30), (e, 0x1B1)])
    add("gjk_search", 0x01199040, c, [d, g],
        {**base, **extra, d: identity + identity},
        [(c, 0x30), (e, 0x1B1)])
    return result


def snapshot(cpu, bias, gprs, xmm):
    """Include the full synthetic arena, live caller stack and register file."""
    digest = hashlib.sha256(cpu.mem_read(bias + DATA, 0x100000))
    digest.update(cpu.mem_read(bias + ESP, 0x800))
    return dict(memory=digest.digest(), gprs=tuple(gprs), xmm=tuple(xmm))


def reference(case, image: bytes, *, instruction_hook=None, memory_hook=None):
    """Run the relocated CE x86 image to the synthetic caller using Unicorn."""
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
    from unicorn import x86_const as x

    cpu = Uc(UC_ARCH_X86, UC_MODE_32)
    cpu.mem_map(BASE, (len(image) + 4095) & ~4095)
    cpu.mem_write(BASE, image)
    cpu.mem_map(DATA, 0x100000)
    cpu.mem_map(ESP & ~4095, 4096)
    cpu.mem_map(RETURN, 4096)
    for address, data in case["mem"].items():
        cpu.mem_write(address, data)
    cpu.mem_write(ESP, _words(RETURN, *case["args"]))
    cpu.reg_write(x.UC_X86_REG_ESP, ESP)
    cpu.reg_write(x.UC_X86_REG_ECX, case["ecx"])
    cpu.reg_write(x.UC_X86_REG_EDX, case.get("edx", 0))
    cpu.reg_write(x.UC_X86_REG_EFLAGS, 0x202)
    cpu.reg_write(x.UC_X86_REG_FPCW, 0x037F)
    cpu.reg_write(x.UC_X86_REG_FPTAG, 0xFFFF)
    cpu.reg_write(x.UC_X86_REG_MXCSR, 0x1F80)
    path = []
    cpu.hook_add(UC_HOOK_CODE, lambda uc, pc, size, data: path.append(pc))
    if instruction_hook is not None:
        cpu.hook_add(UC_HOOK_CODE, instruction_hook)
    if memory_hook is not None:
        from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
        cpu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, memory_hook)
    cpu.emu_start(case["va"], RETURN, count=50000)
    if cpu.reg_read(x.UC_X86_REG_EIP) != RETURN:
        raise ValueError(f"{case['name']} did not return")
    answer = dict(eax=cpu.reg_read(x.UC_X86_REG_EAX), esp=cpu.reg_read(x.UC_X86_REG_ESP),
                  out=[bytes(cpu.mem_read(addr, n)) for addr, n in case["out"]],
                  count=len(path), path=path,
                  scratch=bytes(cpu.mem_read(ESP & ~4095, 4096)))
    answer.update(snapshot(cpu, 0, (cpu.reg_read(getattr(x, "UC_X86_REG_E" + r))
                                    for r in ("AX", "CX", "DX", "BX", "SP", "BP", "SI", "DI")),
                           (cpu.reg_read(x.UC_X86_REG_XMM0 + i) for i in range(8))))
    if case["va"] in (0x01029970, 0x00D9E1A0):
        top = (cpu.reg_read(x.UC_X86_REG_FPSW) >> 11) & 7
        mantissa, exp = cpu.reg_read(x.UC_X86_REG_FP0 + top)
        value = math.ldexp(mantissa, (exp & 0x7FFF) - 16383 - 63)
        answer["st0"] = -value if exp & 0x8000 else value
        if _floats(answer["st0"]) != answer["out"][0]:
            raise ValueError("unexpected ST0 and result slot")
    return answer
