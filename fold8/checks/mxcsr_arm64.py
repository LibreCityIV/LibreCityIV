"""Compare a lifted SSE sequence built with the Android NDK to x86 SSE4.1 on Mac."""
import argparse
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import tempfile

import archive
import lift
import register_arm64 as arm
from unicorn.arm64_const import (UC_ARM64_REG_FPCR, UC_ARM64_REG_LR, UC_ARM64_REG_PC,
                                 UC_ARM64_REG_SP, UC_ARM64_REG_X0)


def exercise(root, pcrecomp):
    module = pcrecomp.resolve() / "tools/lift"
    if hashlib.sha256((module / "lift32_cpu.py").read_bytes()).hexdigest() != lift.PCRECOMP_SHA256:
        raise ValueError("expected pcrecomp e3a44f0")
    os.environ["DW8_PCRECOMP_DIR"] = str(module)
    from tools.lift import gta4_lift
    lifter = gta4_lift.GTA4Lifter(None, lift.BASE, 0x01AEB000)
    # Read back the control word, then isolate each instruction's sticky flags.
    code = bytes.fromhex("0fae10 0fae5804 660f3a08c104 0fae5808 "  # ROUNDPS
                         "0fae10 660f5bd1 0fae580c "              # CVTPS2DQ
                         "0fae10 f30f2dd1 0fae5810 "              # CVTSS2SI
                         "0fae10 f20f2dc9 0fae5814 c3")           # CVTSD2SI
    source = root / "probe.c"
    source.write_text('#define GTA4_USE_LOCAL_MEM 1\n#include "cpu.h"\n'
                      f'uint8_t *g_gta4_mem_base = (uint8_t *){arm.MEM};\n'
                      + lifter.lift_function(code, 0x00D91000))
    tools = archive.toolchain()
    binary, ref, samples = root / "ndk", root / "ref", root / "samples"
    subprocess.run([tools / "aarch64-linux-android29-clang", *archive.compile_flags(root, "2"),
                    "-nostdlib", "-static", "-Wl,-e,L_00D91000", source, "-o", binary], check=True)
    subprocess.run(["clang", "-arch", "x86_64", "-msse4.1", "-std=c11", "-O2",
                    "-I", lift.ce.ROOT / "runtime/core", Path(__file__).with_name("roundps_probe.c"),
                    "-o", ref], check=True)
    subprocess.run([ref, samples], check=True)
    blob = binary.read_bytes()
    pc, = struct.unpack_from("<Q", blob, 24)
    cpu = arm.load(blob)
    data = samples.read_bytes()
    record = struct.Struct("<I16s16s16sII16s")
    if len(data) != 65536 * record.size:
        raise ValueError("incomplete x86 sample set")
    for n, (csr, vector, rounded, ints, si, di, status) in enumerate(record.iter_unpack(data)):
        cpu.mem_write(arm.MEM, struct.pack("<I20x", csr))
        state = bytearray(288)
        state[160:176] = vector
        cpu.mem_write(arm.STATE, bytes(state))
        cpu.reg_write(UC_ARM64_REG_SP, arm.STACK + 65536)
        cpu.reg_write(UC_ARM64_REG_X0, arm.STATE)
        cpu.reg_write(UC_ARM64_REG_LR, arm.EXIT)
        host = ((n >> 3) & 3) << 22
        cpu.reg_write(UC_ARM64_REG_FPCR, host)
        cpu.emu_start(pc, arm.EXIT, count=1024)
        control, actual = struct.unpack("<I16s", cpu.mem_read(arm.MEM + 4, 20))
        if (cpu.reg_read(UC_ARM64_REG_PC) != arm.EXIT or cpu.reg_read(UC_ARM64_REG_FPCR) != host
                or control != csr or actual != status
                or cpu.mem_read(arm.STATE + 144, 48) != rounded + vector + ints
                or cpu.mem_read(arm.STATE + 4, 8) != struct.pack("<II", di, si)):
            raise ValueError(f"mismatch at sample {n}, mxcsr={csr:x}, fpcr={host:x}, "
                             f"x86={status.hex()}, NDK={actual.hex()}")
    print("PASS: 65536 x86 vs lifted NDK pairs, 262144 MXCSR results, four host FPCR modes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pcrecomp", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        exercise(Path(work), args.pcrecomp)
