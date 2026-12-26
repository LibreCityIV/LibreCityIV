"""Build a synthetic i386 PE and optional static ARM64 probes outside the checkout."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
BASE = 0x400000
START = BASE + 0x1000
MEM = 0x1000000
OPCODES = {
    "carry": "01 d0 11 cb", "inc_carry": "40 11 cb",
    "partial": "88 cc 88 d0 0f c8", "s_flags": "01 d0 0f 90 c1 0f 92 c2 0f 9a c3",
    "branch": "85 c9 79 02 f7 d8", "sse_addss": "f3 0f 58 c1", "sse_addps": "0f 58 c1",
    "sse2_shuffle": "66 0f 70 c1 36", "sse3_hadd": "f2 0f 7c c1",
    "ssse3_align": "66 0f 3a 0f c1 05", "sse41_round": "66 0f 3a 08 c1 00",
    "sse42_cmp": "66 0f 3a 63 c1 00", "exchange": "87 02",
    "x87": "d9 e8 d9 e8 de c1 db 1a", "x87_precision": "dd 02 d9 e8 de c1 dc 22 db 5a 08",
    "x87_range": "dd 02 d8 c0 dc 32 db 5a 08",
    # 16 instructions including RET: exercise CE's local registers and flags.
    # ADD/INC/ADC, two stores, SETO CH and SETB CL across an INC, final store.
    "local_flags": ("01 c8 46 11 fb 4f 89 02 89 5a 04 "
                    "01 d8 0f 90 c5 4e 01 c8 47 0f 92 c1 01 d9 01 c8 89 42 08"),
}
CASES = {START + i * 32: (name, bytes.fromhex(code + " c3"))
         for i, (name, code) in enumerate(OPCODES.items())}


def read_pe(path):
    import pefile
    pe = pefile.PE(data=path.read_bytes())
    if (pe.FILE_HEADER.Machine, pe.OPTIONAL_HEADER.ImageBase) != (0x14c, BASE):
        raise ValueError("expected the probe's i386 image")
    for va, (_, code) in CASES.items():
        if pe.get_data(va - BASE, len(code)) != code:
            raise ValueError(f"unexpected bytes at {va:#x}")
    return pe


def fixture(tc, out):
    asm = [".text", ".globl _entry", "_entry:"]
    csv = ["address,name,size,thunk,size_source"]
    tsv = ["entry\tmin\tmax\tchunks\tthunk\tnoreturn\tcallconv\tname"]
    for va, (name, code) in CASES.items():
        if len(code) > 32:
            raise ValueError(f"{name} exceeds the PE's 32-byte function slot")
        asm.extend([".p2align 5,0x90", ".byte " + ",".join(map(str, code))])
        csv.append(f"{va:08X},{name},{len(code)},0,manual")
        tsv.append(f"{va:08X}\t{va:08X}\t{va+len(code)-1:08x}\t1\t0\t0\tunknown\t{name}")
    (out / "data").mkdir()
    (out / "data/function_map.csv").write_text("\n".join(csv) + "\n")
    (out / "symbols").mkdir()
    (out / "symbols/functions.tsv").write_text("\n".join(tsv) + "\n")
    (out / "symbols/exports.tsv").write_text("entry\ttype\tname\tdemangled\n")
    (out / "symbols/jumptables.tsv").write_text("site\ttargets\n")
    (out / "lifter.manifest").touch()
    subprocess.run([tc / "clang", "--target=i686-pc-windows-msvc", "-c", "-x", "assembler",
                    "-o", "sample.obj", "-"], input="\n".join(asm) + "\n", text=True, cwd=out, check=True)
    subprocess.run([tc / "lld-link", "/machine:x86", "/subsystem:console", "/safeseh:no",
                    "/entry:entry", "/nodefaultlib", "/fixed", "/timestamp:0", "/out:sample.exe",
                    "sample.obj"], cwd=out, check=True)
    print("PE SHA-256:", hashlib.sha256((out / "sample.exe").read_bytes()).hexdigest(), flush=True)
    return read_pe(out / "sample.exe")


def inspect(path):
    import capstone
    import iced_x86
    import lief
    import pypcode
    image = lief.PE.parse(str(path))
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    sleigh = pypcode.Context("x86:LE:32:default")
    instructions = ops = 0
    for va, (name, code) in CASES.items():
        if bytes(image.get_content_from_virtual_address(va, len(code))) != code:
            raise ValueError(f"LIEF: unexpected {name}")
        cs = [(i.address, i.size) for i in md.disasm(code, va)]
        iced = [(i.ip, i.len) for i in iced_x86.Decoder(32, code, ip=va)]
        ir = sleigh.translate(code, base_address=va)
        marks = [(o.inputs[0].offset, o.inputs[0].size) for o in ir.ops if o.opcode.name == "IMARK"]
        if not cs == iced == marks or sum(size for _, size in cs) != len(code):
            raise ValueError(f"decoder disagreement: {name}")
        instructions += len(cs)
        ops += len(ir.ops)
        for op in ir.ops:
            if op.opcode.name == "CALLOTHER":
                print(name, "CALLOTHER", op)
    print(f"{instructions} instructions, {ops} p-code ops including IMARK")


def ce(root, pe, out, flags):
    sys.path[:0] = [str(ROOT), str(ROOT / "fold8/checks")]
    from lift import PCRECOMP_SHA256
    folder = root / "tools/lift"
    source = folder / "lift32_cpu.py"
    if hashlib.sha256(source.read_bytes()).hexdigest() != PCRECOMP_SHA256:
        raise ValueError("unexpected pcrecomp revision")
    os.environ["DW8_PCRECOMP_DIR"] = str(folder)
    from tools.lift import gta4_lift
    if Path(gta4_lift.lift32_cpu.__file__).resolve() != source.resolve():
        raise ValueError("different pcrecomp module imported")
    lf = gta4_lift.GTA4Lifter(None, BASE, 0x20000)
    lf.promote_registers = "precise"
    lf.ordered_sse = True
    src = ['#define GTA4_USE_LOCAL_MEM 1', '#include "cpu.h"', '#include "cpu_fpu_ext.h"',
           '#include "lifted_registers.h"', '#include "lifted_sse.h"', '#include "lifted_flags.h"',
           f'uint8_t *g_gta4_mem_base = (uint8_t *){MEM};',
           'void abort(void) { __builtin_trap(); }',
           'void gta4_recomp_todo(unsigned v, const char *t) { __builtin_trap(); }',
           'const unsigned offsets[] = {offsetof(CPU, esp), offsetof(CPU, cf), '
           'offsetof(CPU, fpu_cw_xor), offsetof(CPU, xmm), offsetof(CPU, mxcsr_xor), 0};']
    for va, (name, code) in CASES.items():
        before = lf.register_stats["promoted"]
        src.append(lf.lift_function(pe.get_data(va - BASE, len(code)), va))
        if name == "local_flags" and lf.register_stats["promoted"] == before:
            raise ValueError("CE did not promote the local_flags probe")
    print("CE register selection:", dict(lf.register_stats))
    (out / "ce.c").write_text("\n".join(src))
    subprocess.run([*flags, "-std=c11", "-DGTA4_FOLD8_CE=1", "-I", ROOT / "runtime/core",
                    "-Wl,-e,L_00401000", "ce.c", "-o", "ce.elf"], check=True, cwd=out)


def xrc(root, out, flags):
    env = {k: v for k, v in os.environ.items() if not k.startswith("XRC_")}
    subprocess.run([root / "xrc", "--exe", "sample.exe", "--data", "data", "--all",
                    "--out", "xrc", "--report", "report.tsv", "--table", "table.c"],
                   cwd=out, check=True, env=env)
    (out / "mem.c").write_text(
        '#include <stddef.h>\n#include "xrc.h"\n'
        f'unsigned char *xrc_mem = (unsigned char *){MEM};\n'
        'const unsigned offsets[] = {offsetof(XCtx, esp), offsetof(XCtx, eflags_sys), '
        'offsetof(XCtx, fcw), offsetof(XCtx, x), offsetof(XCtx, mxcsr), 0};\n')
    subprocess.run([*flags, "-std=c11", "-I", root / "include", "-Wl,-e,xf_00401000",
                    "xrc/page_0040.c", "mem.c", "-o", "xrc.elf"], check=True, cwd=out)


def swarc(root, exe, libs, out, cc, flags):
    subprocess.run([exe, "--exe", "sample.exe", "--symbols", "symbols", "--out", "sw"],
                   cwd=out, check=True)
    bodies = re.findall(r"void f_([0-9A-F]{8})\([^\n]+\{(.*?)\n\}",
                        (out / "sw/gen_000.cpp").read_text(), re.S)
    if len(bodies) != len(CASES) or {int(va, 16) for va, _ in bodies} != CASES.keys():
        raise ValueError("unexpected SwARc output layout")
    # Keep all implemented functions, drop explicit traps and the platform's dispatch table.
    names = [va for va, body in bodies if "::recomp::Unimplemented(" not in body]
    src = ['#include <cstddef>', '#include "sw/gen_000.cpp"',
           f'namespace recomp {{ uint8_t *g_guest_base = (uint8_t *){MEM}; }}',
           'namespace recomp { [[noreturn]] void FatalF(const char *, ...) { __builtin_trap(); } }',
           'using recomp::Ctx;',
           'extern "C" const unsigned offsets[] = {offsetof(Ctx, esp), offsetof(Ctx, eflags), '
           'offsetof(Ctx, fpu.cw), offsetof(Ctx, xmm), offsetof(Ctx, mxcsr), offsetof(Ctx, fpu.empty)};']
    for va in names:
        src.append(f'extern "C" void sf_{va}(Ctx& c) {{ recomp::gen::f_{va}(c); }}')
    (out / "sw.cpp").write_text("\n".join(src))
    builtins = subprocess.check_output([cc, "-print-libgcc-file-name"], text=True).strip()
    subprocess.run([cc, *flags, "-std=c++20", "-I", root / "src", "-I", root / "platforms/win32/src",
                    "-fno-exceptions", "-fno-rtti", "-fno-stack-protector", "-ffunction-sections",
                    "-fdata-sections", "-Wl,--gc-sections,-e,sf_00401000,-u,offsets",
                    *["-Wl,-u,sf_" + va for va in names], "sw.cpp", libs / "libfp.a",
                    libs / "libsoftfloat.a", builtins, "-o", "swarc.elf"], cwd=out, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ndk-bin", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--inspect", action="store_true", help="Cross-check decoders and list CALLOTHER")
    parser.add_argument("--pcrecomp", type=Path, help="Pinned repository for the CE lifter")
    parser.add_argument("--xrc", type=Path, help="XRC source directory with the built xrc executable")
    parser.add_argument("--swarc", nargs=3, type=Path, metavar=("SOURCE", "RECOMP_LIFT", "ARM_LIBS"))
    args = parser.parse_args()
    tc, out = args.ndk_bin.resolve(), args.out.resolve()
    if out.exists() or out.is_relative_to(ROOT):
        parser.error("choose a fresh external output directory")
    out.mkdir(mode=0o700)
    pe = fixture(tc, out)
    if args.inspect:
        inspect(out / "sample.exe")
    flags = ["-O2", "-fPIC", "-fno-omit-frame-pointer", "-fvisibility=hidden",
             "-mno-outline-atomics", "-nostdlib", "-static"]
    c = [tc / "aarch64-linux-android29-clang", *flags]
    if args.pcrecomp:
        ce(args.pcrecomp.resolve(), pe, out, c)
    if args.xrc:
        xrc(args.xrc.resolve(), out, c)
    if args.swarc:
        swarc(*(p.resolve() for p in args.swarc), out, tc / "aarch64-linux-android29-clang++", flags)


if __name__ == "__main__":
    main()
