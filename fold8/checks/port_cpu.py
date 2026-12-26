"""Audit the pinned CE blocks and contrast isolated XCHG translations, on Mac only."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

import ce
import lift

HERE = Path(__file__).resolve().parent
CFG = "f68fad222f140a168cd403bed4efc370618557192a70347f78d98ea82b7b2d58"
SPECIAL = {"xadd", "cmpxchg", "cmpxchg8b", "mfence", "lfence", "sfence",
           "stmxcsr", "ldmxcsr", "roundps"}


def check_delta(previous, current):
    # One longer function reshuffles the weighted chunks. Compare by function
    # name, preserving the original x86 addresses and operands in comments.
    def bodies(root):
        if (root / "complete").read_text().strip() != ce.CE_SHA256:
            raise ValueError("untrusted CE lift")
        code = {}
        edited = re.compile(rb"(?m)^.*?(/\* [0-9A-F]{8}: (?:(?:fnstcw|fldcw|fistp|frndint) |xchg dword ptr ))")
        for path in (root / "chunks").glob("gta4_chunk_*.c"):
            for part in path.read_bytes().split(b"\nvoid L_")[1:]:
                name, body = part.split(b"(", 1)
                if name in code:
                    raise ValueError("duplicate CE definition")
                body = body.split(b"\n}", 1)[0]
                normalized = edited.sub(rb"\1", body)
                code[name] = hashlib.sha256(body).digest(), hashlib.sha256(normalized).digest()
        return code

    for name in ("gta4_lifted_table.c", "gta4_lifted_decls.h"):
        if (previous / "chunks" / name).read_bytes() != (current / "chunks" / name).read_bytes():
            raise ValueError(f"{name} changed")
    old, new = bodies(previous), bodies(current)
    if old.keys() != new.keys() or len(new) != 47400:
        raise ValueError("different definition inventory")
    changed = {k for k in old if old[k][0] != new[k][0]}
    remaining = {k for k in changed if old[k][1] != new[k][1]}
    if len(changed) != 285 or remaining != {b"0129A490"}:
        raise ValueError("unexpected changes outside x87, XCHG and the character switch")
    print("C definitions", len(new), "changed", len(changed), "after masking x87 and XCHG", remaining)


def audit(pe_path, directory):
    import capstone
    import pefile
    data = pe_path.read_bytes()
    cfg = (directory / "cfg/GTAIV_cfg.json").read_bytes()
    if (hashlib.sha256(data).hexdigest() != ce.CE_SHA256 or
            (directory / "complete").read_text().strip() != ce.CE_SHA256 or
            hashlib.sha256(cfg).hexdigest() != CFG):
        raise ValueError("expected CE and the corrected Fold8 lift")
    # Examine instruction forms, without relocating absolute operands.
    section = next(s for s in pefile.PE(data=data, fast_load=True).sections
                   if s.Name.rstrip(b"\0") == b".text")
    raw = section.get_data()
    base = lift.BASE + section.VirtualAddress
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    blocks = {tuple(int(k, 16) for k in b) for f in json.loads(cfg)["functions"].values()
              for b in f["blocks"]}
    count, sites = 0, {}
    for start, end in sorted(blocks):
        last = start
        for address, size, op, args in md.disasm_lite(raw[start-base:end-base], start):
            last = address + size
            count += 1
            if op.startswith("lock ") or op in SPECIAL or (op == "xchg" and "[" in args):
                sites[address] = (op, args)
        if last != end:
            raise ValueError("partial decode")
    if count != 2830649:
        raise ValueError("unexpected instruction count")
    print("ranges", len(blocks), "instructions", count, Counter(op for op, _ in sites.values()))
    expected = {a for a, (op, _) in sites.items() if op == "xchg"}
    actual, kinds = set(), Counter()
    for i in range(256):
        text = (directory / f"chunks/gta4_chunk_{i:03}.c").read_text()
        if ": xchg " not in text:
            continue
        for match in re.finditer(r"(?m)^([^\n]*)/\* ([0-9A-F]{8}): xchg [^\n]*ptr", text):
            code = match[1]
            actual.add(int(match[2], 16))
            kind = ("atomic" if "atomic_xchg32(" in code else
                    "split" if "rd32(" in code and "wr32(" in code else "unknown")
            kinds[kind] += 1
    if expected != actual or kinds != {"atomic": 5}:
        raise ValueError("memory exchanges differ between CFG and lift")
    print("memory XCHG", dict(kinds), sorted(f"{a:08X}" for a in actual))
    print("ROUNDPS", [args.split(",")[-1].strip()
          for op, args in sites.values() if op == "roundps"])
    return Counter(args for op, args in sites.values() if op == "xchg")


def probe(pcrecomp, ndk, forms):
    module = pcrecomp.resolve() / "tools/lift"
    if hashlib.sha256((module / "lift32_cpu.py").read_bytes()).hexdigest() != lift.PCRECOMP_SHA256:
        raise ValueError("expected pinned lift32_cpu.py")
    os.environ["DW8_PCRECOMP_DIR"] = str(module)
    from tools.lift import gta4_lift
    lifter = gta4_lift.GTA4Lifter(None, lift.BASE, 0x01AEB000)
    variants = []
    # Synthetic x86 instructions for the three observed register combinations.
    for reg, raw in (("ecx", "8701"), ("esi", "8706"), ("esp", "870424")):
        ins, = lifter.md.disasm(bytes.fromhex(raw), lift.BASE + 4096)
        if ins.mnemonic != "xchg" or not forms.pop(ins.op_str, 0):
            raise ValueError("revisit register combinations")
        base = " ".join(gta4_lift.Lifter.translate(lifter, ins, set()))
        candidate = " ".join(lifter.translate_opt(ins, set(), 0))
        for label, code in (("base", base), ("test", candidate)):
            variants.append(f"void {label}_{reg}(CPU *c) {{ uint8_t *const _gta4_m = g_gta4_mem_base; {code} }}")
        if reg == "ecx":
            # Deterministic interleaving, with no C data race. Run a second
            # complete exchange between the generated read and write.
            read, _, write = base.partition(";")
            if "rd32(" not in read or "wr32(" not in write:
                raise ValueError("split translation changed, review the counterexample")
            variants.append("void interleaved(CPU *c) { uint8_t *const _gta4_m = g_gta4_mem_base; "
                            + read + "; base_ecx(&cpu[1]); " + write + " }")
    if forms:
        raise ValueError("uncovered XCHG form")
    with tempfile.TemporaryDirectory() as work:
        directory = Path(work)
        (directory / "exchange.inc").write_text("\n".join(variants))
        flags = ["-std=c11", "-DGTA4_FOLD8_CE=1", "-I", ce.ROOT / "runtime/core",
                 "-I", directory, HERE / "port_exchange.c"]
        binary = directory / "test"
        for mode in ([], ["-DGTA4_USE_LOCAL_MEM=1"]):
            print("local memory" if mode else "global memory", flush=True)
            subprocess.run(["clang", "-O2", "-fsanitize=address,undefined",
                            "-fno-sanitize-recover=all", *mode, *flags, "-o", binary], check=True)
            subprocess.run([binary], check=True, timeout=30)
            asm = directory / "probe.s"
            subprocess.run([ndk / "aarch64-linux-android29-clang", "-O1", "-fPIC",
                            "-S", *mode, *flags, "-o", asm], check=True)
            for reg in ("ecx", "esi", "esp"):
                for name in ("base_", "test_"):
                    body = asm.read_text().split("\n" + name + reg + ":", 1)[1].split(".Lfunc_end", 1)[0]
                    ops = re.findall(r"\b(?:__aarch64_swp4_\w+|swpal|ldaxr|stlxr)\b", body)
                    print(name + reg, ops)
                    if bool(ops) != (name == "test_"):
                        raise ValueError("inspect NDK output")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("pe", "lift", "pcrecomp", "ndk-bin"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--baseline", type=Path, help="Optional trusted pre-fix CE lift")
    opt = parser.parse_args()
    if opt.baseline:
        check_delta(opt.baseline, opt.lift)
    probe(opt.pcrecomp, opt.ndk_bin, audit(opt.pe, opt.lift))
