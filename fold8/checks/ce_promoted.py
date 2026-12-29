"""Cross-check raw CE lifter outputs against x86. Compile trusted chunks as emitted."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random
import struct
import subprocess
import tempfile

import archive
import ce_aot
import ce_cases
import ce_compare
import ce_jit
import ce_local
import port_codegen


# Pin the inputs of the comparison only. The compiler has no dependency
# on this list. Include short, deliberately unpromoted functions as controls.
REFERENCE = {
    **ce_local.REVIEWED,
    "00D91700": "ee312a43818e6ce05f50c0938a92b2a77f530dd2f2136f7ca9b8999ee52496e8",
    "00D9E1A0": "863fbe27b015c45c739fd18e0aa980650ad476b3a21502c721e265bdd4c35d94",
    "00DC0510": "6a1fa71b095dc25b9b78f23341885988939b72d33fe34192753f3b22ef5e2b1c",
    "00DC0550": "ea9d734182c6c691bcaffea2be79c5533117aebfd4d3321bbbfad3237d2db643",
    "00DD5960": "d56c18d7d83490bb56b673144c14c7eeb39e329bce08f7f860cd92c2d6731bb4",
    "01029970": "af3ceee0eb60f3ed5d5d61450730885f99ecf949612e3417bd1a51bc58b0fb3a",
}

# Post-CRT geometry reaches two more simplex helpers and their callees.
# Keep these and the three initializers out of the historical microbenchmarks.
GEOMETRY = {
    "00D965B0": "f32b02c3d77b2d5ffeba390d8fa45963edf9367b7d878670cdf65dc6debcbae8",
    "00D965E0": "c334cf63e34a5898d8a5e911e36c2607bf799d91e1599e425c298ebbc85bc918",
    "00D965F0": "d4786b1b02d62585cfb654faccd6aac6fb3607d13ebb84c775d733269f52ca29",
    "00DA8140": "61dbf0ae0193021ea2bb8c144dd1efbde87cc751c798770cc017f43eeda9f73d",
    "00DC04C0": "494a816526f17fb29c7766f88d3faad1d4adc1d35488f24afe6bafc1f1d82f8b",
    "00DC0590": "6445cccd17329b534e35d8e762fb8014edcf47b7cdcfa4f0c05961e40eee7197",
    "01003800": "89dd8f6a779d65678f7dd456e64de273a1b4598ac3a3f9e9177e1886bda6ab39",
    "011A8E40": "306e56372506014d5a3400bedde7e52ef0ca290cb877f4dd33bed75d637d9bde",
    "011A9650": "3151ce46307d6e651cbcb20f45a4943c74075c10f380e1b962b6dd173fa9141f",
    "017EBDF0": "fdc6796f65f1d216fef2198bfbea9ec76dbcb3c52f105620fc1a3e2069daecc4",
    "017EBF20": "c89073daf5ee27c18ae6ffcdd1cec5f300d2c14b4d1f1e3e47c85428ee9ff047",
    "017F22D0": "b83cdf7dddd6bdbd3902cafdd78b359d04e56b32dee97f2432afd40a6164f831",
}


def frames(objects):
    """Report each entry's own frame, independent of inlining and dynamic accesses."""
    sizes = {}
    for obj in objects:
        for line in obj.with_suffix(".su").read_text().splitlines():
            origin, size, kind = line.split("\t")
            name = origin.rsplit(":", 1)[-1]
            if name.startswith("L_") and name[2:] in REFERENCE:
                if kind != "static" or name in sizes:
                    raise ValueError(f"{name}: ambiguous stack usage")
                sizes[name] = int(size)
    if set(sizes) != {"L_" + va for va in REFERENCE}:
        raise ValueError("incomplete frame reports")
    return sizes


def build(chunks, work, level, jobs, baseline, *, strict_fp=False, geometry=False):
    reviewed = REFERENCE | GEOMETRY if geometry else REFERENCE
    units = port_codegen.locate_leaves(chunks.glob("gta4_chunk_*.c"), reviewed)
    if baseline:
        for va, sha in reviewed.items():
            port_codegen.reviewed_leaf(units[va].read_text(), va, sha)
    work.mkdir()
    cc = archive.toolchain() / "aarch64-linux-android29-clang"
    flags = archive.compile_flags(chunks, level)
    if strict_fp:
        flags.append("-ffp-model=strict")

    def compile_unit(path):
        obj = work / path.with_suffix(".o").name
        subprocess.run([cc, *flags, "-fstack-usage", "-c", path, "-o", obj], check=True)
        return obj

    # Compile entire translation units, preserving their includes, surrounding
    # definitions and compiler decisions. Only the linker discards unused sections.
    with ThreadPoolExecutor(jobs) as pool:
        objects = list(pool.map(compile_unit, sorted(set(units.values()))))
    traps = work / "traps.c"
    traps.write_text((ce_local.COMMON_TRAPS if geometry else ce_local.TRAPS) +
                     "\nuint8_t *g_gta4_mem_base;\n")
    lib = work / "probe.elf"
    roots = [f"-Wl,-u,L_{va}" for va in reviewed]
    subprocess.run([cc, *flags, "-nostdlib", "-static", "-Wl,--gc-sections",
                    "-Wl,-e,L_01007C90", *roots, *objects, traps, "-o", lib], check=True)
    symbols = ce_aot._read_elf(lib, lib.stat().st_mtime_ns, lib.stat().st_size, True)[1]
    entries = {symbols["L_" + va][0]: int(va, 16) for va in reviewed}
    return lib, entries, frames(objects)


def verify_writes(name, trace):
    """The compared state, stack and arena must cover every non-host write."""
    stack = ce_aot.MEM + (ce_cases.ESP & ~4095)
    arena = ce_aot.MEM + ce_cases.DATA
    ranges = ((ce_aot.SP - 65536, ce_aot.SP), (ce_aot.CPU, ce_aot.CPU + 0x120),
              (stack, stack + 4096), (arena, arena + 0x100000))
    for _, _, accesses in trace:
        for kind, addr, size in accesses:
            if kind == "w" and not any(lo <= addr and addr + size <= hi for lo, hi in ranges):
                raise ValueError(f"{name}: write outside compared memory at {addr:#x}")


def measure(case, image, ref, calls, built, variant):
    lib, entries, frame = built
    name = f'{case["name"]} ({variant})'
    answer = ce_aot.run(case, image, lib, probe=True)
    ce_compare.validate(name, ref, answer)
    trace = answer["trace"]
    ce_compare.check_calls(trace, calls, entries)
    verify_writes(name, trace)
    ops = ce_compare.metrics(trace, True)
    # This lower bound records the deepest actual stack access including
    # callees. A reserved but untouched part of the frame need not appear.
    touched = max((ce_aot.SP - addr for _, _, accesses in trace for _, addr, _ in accesses
                   if ce_compare.region(addr, True) == "stack"), default=0)
    metrics = dict(total=ops["total"], state=ops["state_r"] + ops["state_w"],
                   xmm=ops["xmm"], guest=ops["guest"], stack=ops["stack"],
                   frame_bytes=frame[f'L_{case["va"]:08X}'], touched_bytes=touched)
    return metrics, (answer["state"], answer["scratch"])


def compare(image, baseline, promoted, level):
    rows = []
    for case in ce_cases.cases():
        va = f'{case["va"]:08X}'
        ref = ce_cases.reference(case, image)
        calls = ce_compare.x86_calls(image, ref["path"])
        before, control = measure(case, image, ref, calls, baseline, "baseline")
        after, result = measure(case, image, ref, calls, promoted, "promoted")
        for field, a, b in zip(("CPU", "guest stack"), control, result):
            if a != b:
                byte = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
                raise ValueError(f"{case['name']}: {field} differs at byte {byte:#x}")
        row = dict(case=case["name"], va=va, opt=level, x86=ref["count"], calls=len(calls))
        for key in before:
            row[key + "_before"] = before[key]
            row[key + "_after"] = after[key]
        row["change_pct"] = round(100 * (after["total"] - before["total"]) / before["total"], 2)
        rows.append(row)
    if len(rows) != 16:
        raise ValueError("unexpected set of CE inputs")
    return rows


def stress_inputs():
    from register_arm64 import SPECIAL
    rng = random.Random(4373)
    for tc in ce_cases.cases():
        name = tc["name"]
        if name not in ("adpcm", "plane", "overlap"):
            continue
        for i in range(32 if name == "adpcm" else 24):
            mem = dict(tc["mem"])
            if name == "adpcm":
                mem[tc["ecx"]] = struct.pack("<hB", rng.randint(-32768, 32767), rng.randrange(89))
                mem[tc["args"][1]] = rng.randbytes(8)
                kind = "random"
            else:
                # Vary just the four 3D points. Preserve bounds and axes.
                kind = "finite" if i < 12 else "special"
                for j, addr in enumerate(sorted(mem)[:4]):
                    if kind == "finite":
                        mem[addr] = ce_cases._floats(*(rng.randint(-6, 6) for _ in range(3)))
                    else:
                        mem[addr] = ce_cases._words(*(SPECIAL[(i+2*j+k) % len(SPECIAL)] for k in range(3)))
            yield dict(tc, mem=mem), kind, i


def stress(image, before, after):
    """Distinguish pre-existing x86 disagreements from changes introduced by the pass."""
    def diff(a, b, keys):
        return " ".join(k for k in keys if a.get(k) != b.get(k))

    for case, kind, i in stress_inputs():
        ref = ce_cases.reference(case, image)
        a, b = [ce_aot.run(case, image, lib, probe=True) for lib in (before, after)]
        for answer in (a, b):
            verify_writes(case["name"], answer["trace"])
        yield dict(case=case["name"], kind=kind, trial=i,
                   before_x86=diff(a, ref, ce_compare.KEYS), after_x86=diff(b, ref, ce_compare.KEYS),
                   changed=diff(a, b, ("state", "scratch", "memory")))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("exe", "baseline", "promoted", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--opt", choices=("1", "2"), default="2")
    parser.add_argument("--stress", type=Path, help="Record extra comparisons and fail on ARM64 changes")
    parser.add_argument("--strict-fp", action="store_true", help="Compile both probes with -ffp-model=strict")
    opt = parser.parse_args()
    image = ce_jit.read_image(opt.exe)
    with tempfile.TemporaryDirectory() as work:
        baseline = build(opt.baseline, Path(work) / "before", opt.opt, opt.jobs, True, strict_fp=opt.strict_fp)
        promoted = build(opt.promoted, Path(work) / "after", opt.opt, opt.jobs, False, strict_fp=opt.strict_fp)
        rows = compare(image, baseline, promoted, opt.opt)
        if opt.stress:
            checks = list(stress(image, baseline[0], promoted[0]))
            ce_compare.write_csv(opt.stress, checks)
    ce_compare.write_csv(opt.out, rows)
    print("case ARM64_before ARM64_after change_pct")
    for row in rows:
        print(row["case"], row["total_before"], row["total_after"], row["change_pct"])
    if opt.stress:
        for key in ("before_x86", "after_x86", "changed"):
            print(f"{key}: {sum(bool(r[key]) for r in checks)}/{len(checks)}")
        if any(r["changed"] for r in checks):
            raise SystemExit("extra inputs changed under promotion")


if __name__ == "__main__":
    main()
