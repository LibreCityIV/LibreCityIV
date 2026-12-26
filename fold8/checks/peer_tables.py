"""Check switch recovery against the original CE with synthetic inputs on Mac."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile

import ce
import lift
import port_cpu

START, SWITCH, DEFAULT = 0x0129A490, 0x0129A4A6, 0x0129DB9D
STACK, END = 0x18000, 0x11000
VALUES = [0, 0x1f, *range(0x20, 0x948), 0x948, 0xffff]
CALLER, LENGTH, TEXT = 0x0129A440, 0x01256CB0, 0x20000
STRINGS = ("", "Hello", "Test 123", "Тест", "Москва", "AБ", "\u021f", "\u0220", "\u0947", "\u0948")


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def walk(pe, cfg):
    entries = cfg["functions"]
    tables = [t for fn in entries.values() for t in fn["jumptables"].values()]
    print("tables", len(tables), "over 256", sum(len(t["targets"]) > 256 for t in tables),
          "at cap", sum(len(t["targets"]) == 512 for t in tables))
    check(len(tables) == 2615 and sum(len(t["targets"]) == 512 for t in tables) == 1,
          "unexpected table inventory")
    rel = {lift.BASE + e.rva for b in pe.DIRECTORY_ENTRY_BASERELOC for e in b.entries if e.type == 3}
    lo, hi = (int(cfg[k], 16) for k in ("text_start", "text_end"))
    for name, fn in entries.items():
        for jump, table in fn["jumptables"].items():
            if len(table["targets"]) < 256:
                continue
            start = int(table["table"], 16)
            targets = []
            addr = start
            while addr in rel:
                dest = pe.get_dword_at_rva(addr-lift.BASE)
                if dest in rel or not lo <= dest < hi:
                    break
                targets.append(dest)
                addr += 4
            old = [int(x, 16) for x in table["targets"]]
            check(old == targets[:len(old)], "CFG prefix differs")
            print("jump", jump, "in CFG", len(old), "relocation run", len(targets))
            if int(jump, 16) == 0x00E802E1:
                check(len(old) == 512 and len(targets) == 543, "merged adjacent tables")
            if int(jump, 16) == SWITCH:
                check(int(name, 16) == START and len(targets) == len(set(targets)) == 2344,
                      "unexpected switch layout")
                sample = start, targets, rel
    return sample


def generate(pe, cfg, directory, module, baseline):
    table, targets, rel = walk(pe, cfg)
    check(hashlib.sha256((module / "lift32_cpu.py").read_bytes()).hexdigest() == lift.PCRECOMP_SHA256,
          "expected pinned lift32_cpu.py")
    os.environ["DW8_PCRECOMP_DIR"] = str(module.resolve())
    from tools.lift import gta4_lift

    def read(va, length):
        return bytes(pe.get_data(va - lift.BASE, length))

    lifter = gta4_lift.GTA4Lifter(None, lift.BASE, 0x01AEB000, read_va=read)
    lifter.reloc_vas = rel
    entry = cfg["functions"][f"0x{START:08X}"]

    def local(root, va):
        prefix = f"void L_{va:08X}("
        for path in (root / "chunks").glob("gta4_chunk_*.c"):
            source = path.read_text()
            pos = source.find(prefix)
            if pos >= 0:
                return source[pos:source.index("\n}", pos)+2]
        raise ValueError(f"missing generated function {va:08X}")

    current = local(directory, START)
    prefix = f"void L_{START:08X}("
    arms = {int(k, 16) for k in re.findall(r"if \(_jt == GVA\(0x([A-F0-9]+)\)\)", current)}
    check(arms == set(targets) and "dispatch_jmp(c, _jt)" in current, "generated switch incomplete")
    registry = (directory / "chunks/gta4_lifted_table.c").read_text()
    registered = {int(k, 16) for k in re.findall(r"\{ 0x([0-9A-F]{8})u,", registry)}
    check(START in registered and not registered.intersection(targets[512:]), "dispatch changed")
    body = read(START, DEFAULT+4-START)
    ins = list(lifter.md.disasm(body, START))
    check([it.mnemonic for it in ins[:6]] == ["mov", "movzx", "add", "cmp", "ja", "jmp"]
          and ins[2].operands[1].imm == -32 and ins[3].operands[1].imm == len(targets)-1
          and ins[4].operands[0].imm == DEFAULT and ins[5].address == SWITCH
          and ins[5].operands[0].mem.disp == table, "missing range proof")
    check([it.address for it in ins[6:-2:2]] == sorted(targets)
          and all(it.mnemonic == "mov" for it in ins[6::2])
          and all(it.mnemonic == "ret" for it in ins[7::2])
          and ins[-2].address == DEFAULT, "review switch arms")
    blocks = [(int(a, 16), int(b, 16)) for a, b in entry["blocks"]]
    check(blocks == [(START, DEFAULT+4)], "unexpected CFG blocks")
    check(entry["jumptables"][f"0x{SWITCH:08X}"]["targets"] ==
          [f"0x{v:08X}" for v in targets], "unexpected CFG targets")
    ir = lifter.disasm_function_blocks_ir(blocks, START)
    check(ir[3][SWITCH] == targets, "fallback decoder dropped targets")
    stale = [(START, targets[512]), (DEFAULT, DEFAULT+4)]
    repaired = lifter.disasm_function_blocks_ir(stale, START, {SWITCH: targets[:512]})
    check(repaired[1:] == ir[1:] and [i.address for i in repaired[0]] == [i.address for i in ir[0]],
          "published CFG upgrade differs from fresh decoding")
    if baseline:
        check((baseline / "complete").read_text().strip() == ce.CE_SHA256, "expected CE baseline")
        original = local(baseline, START)
        check(original.count("if (_jt ==") == 512, "expected a pre-fix baseline")
    else:
        original = lifter.emit_function_ir(START, ir[1], ir[0], ir[2], ir[3])
    caller = local(directory, CALLER)
    test = caller.replace("void L_0129A440(", "void test_caller(").replace("L_0129A490(c)", "expanded(c)")
    code = "\n".join([original, current.replace(prefix, "void expanded("), local(directory, LENGTH), caller, test])
    return code, body, table, read(table, 4*len(targets)), read(CALLER, 69), read(LENGTH, 27)


def oracle(body, table, raw):
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, x86_const as x
    emu = Uc(UC_ARCH_X86, UC_MODE_32)
    emu.mem_map(0, 0x2000000)
    emu.mem_write(START, body)
    emu.mem_write(table, raw)
    for value in VALUES:
        emu.mem_write(STACK, struct.pack("<II", END, value))
        emu.reg_write(x.UC_X86_REG_ECX, 0)
        emu.reg_write(x.UC_X86_REG_ESP, STACK)
        emu.emu_start(START, END, count=12)
        check(emu.reg_read(x.UC_X86_REG_EIP) == END, "reference exit")
        yield tuple(emu.reg_read(r) for r in (x.UC_X86_REG_EAX, x.UC_X86_REG_ECX, x.UC_X86_REG_ESP))


def strings(body, table, raw, caller, length, records, baseline):
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, x86_const as x
    emu = Uc(UC_ARCH_X86, UC_MODE_32)
    emu.mem_map(0, 0x2000000)
    for pos, code in [(START, body), (table, raw), (CALLER, caller), (LENGTH, length)]:
        emu.mem_write(pos, code)
    missing = []
    for sample in STRINGS:
        data = sample.encode("utf-16le").ljust(32, b"\0")
        emu.mem_write(TEXT, data)
        emu.mem_write(STACK, struct.pack("<III", END, TEXT, 16))
        emu.reg_write(x.UC_X86_REG_ESP, STACK)
        emu.emu_start(CALLER, END, count=500)
        check(emu.reg_read(x.UC_X86_REG_EIP) == END, "caller exit")
        expected = emu.mem_read(TEXT, 32)
        for k in range(2):
            fallback, esp, out = next(records)
            if fallback:
                check(baseline and k == 0, "production caller fallback")
                missing.append(sample)
            else:
                check(esp == STACK+4 and out == expected, "caller memory/ESP")
    print("caller inputs", len(STRINGS), "control fallbacks", len(missing), "production 0")
    check(missing == ([s for s in STRINGS if any(0x220 <= ord(c) <= 0x947 for c in s)] if baseline else []),
          "caller coverage changed")
    check(next(records, None) is None, "excess results")


def compare(code, body, table, raw, caller, length, baseline):
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        (root / "switch.inc").write_text(code)
        binary = root / "probe"
        subprocess.run(["clang", "-O0", "-std=c11", "-DGTA4_FOLD8_CE=1",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        "-I", ce.ROOT / "runtime/core", "-I", work,
                        Path(__file__).with_name("peer_tables.c"), "-o", binary], check=True)
        payload = struct.pack("<III", table, len(raw), len(VALUES)) + raw
        payload += struct.pack(f"<{len(VALUES)}I", *VALUES)
        payload += b"".join(s.encode("utf-16le").ljust(32, b"\0") for s in STRINGS)
        result = subprocess.check_output([binary], input=payload, timeout=30)
    missing, errors = [0, 0], [0, 0]
    end = len(VALUES)*32
    results = struct.iter_unpack("<4I", result[:end])
    for v, ref in zip(VALUES, oracle(body, table, raw), strict=True):
        for k in range(2):
            *regs, fallback = next(results)
            if fallback:
                check(0x220 <= v <= 0x947 and fallback == struct.unpack_from("<I", raw, 4*(v-32))[0],
                      "unexpected fallback")
                missing[k] += 1
            else:
                errors[k] += tuple(regs) != ref
    print("inputs", len(VALUES), "fallback control/production", missing, "wrong returns", errors)
    check(next(results, None) is None and missing == [1832 if baseline else 0, 0] and errors == [0, 0], "unexpected results")
    strings(body, table, raw, caller, length, struct.iter_unpack("<II32s", result[end:]), baseline)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("pe", "lift", "pcrecomp"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--baseline", type=Path, help="Optional trusted pre-fix CE lift")
    opt = parser.parse_args()
    cfg = (opt.lift / "cfg/GTAIV_cfg.json").read_bytes()
    check(hashlib.sha256(cfg).hexdigest() == port_cpu.CFG
          and (opt.lift / "complete").read_text().strip() == ce.CE_SHA256, "expected corrected CE lift")
    pe, _ = lift.relocate(opt.pe.read_bytes())
    compare(*generate(pe, json.loads(cfg), opt.lift, opt.pcrecomp / "tools/lift", opt.baseline), opt.baseline)


if __name__ == "__main__":
    main()
