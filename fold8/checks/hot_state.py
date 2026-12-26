"""Count direct x19-based guest state accesses in five reviewed joined ARM64 functions.

Counts instruction sites and cpu-clock:u top PCs separately. No stack attribution,
alias reconstruction, cycle accounting or estimate of removable instructions.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess

import archive
import host_samples as hs

SHA = "701af6fe92df22f5224a18e6fd200800ee41dc5474febb93d7e31cd77e46c581"
BUILD = "4c91b94c4effe79aeac2af8f125d849b249bea10"
# Code sizes from NDK r28c llvm-nm -S on that exact unstripped library.
SIZES = {"L_01153270": 0x21f0, "L_01199040": 0x4b68, "L_0123DB80": 0x3ba0,
         "L_0101FE90": 0x14b4, "L_0123F600": 0x2568}
DIRECT = re.compile(r"\[x19(?:, #(0x[0-9a-f]+))?\]$")
SYNC = re.compile(r"^(?:yield|wfe|wfi|sev|dmb|dsb|isb|svc|cas|swp|ldax|ldar|ldx[pr]|stlx|stx[pr]|stlr"
                  r"|(?:ld|st)(?:add|clr|eor|set|smax|smin|umax|umin))")
FP = {"fmul", "fadd", "fsub", "fdiv", "fmadd", "fmsub", "fsqrt", "fcmp", "fcmpe"}


def classify(op, args):
    # runtime/core/cpu.h. Classify pairs once by the first byte addressed.
    if op in ("ldr", "str", "ldur", "stur", "ldp", "stp", "ldrb", "strb", "ldrh", "strh"):
        match = DIRECT.search(args)
        if match:
            offset = int(match[1] or "0", 16)
            for end, region in ((0x20, "gpr"), (0x40, "eip_flags"),
                                (0x90, "fpu_and_segments"), (0x110, "xmm")):
                if offset < end:
                    return ("load_" if op.startswith("ld") else "store_") + region
    if op in FP:
        return "fp_arithmetic_compare"
    return "sync_opcode" if SYNC.match(op) else "other"


def parse_dump(text, sizes):
    blocks = {}
    saved = set()
    name = None
    for line in text.splitlines():
        label = re.match(r"^([0-9a-f]+) <(L_[0-9A-F]{8})>:", line)
        if label:
            name = label[2]
            hs.check(name in sizes and name not in blocks, "unexpected function")
            blocks[name] = {}
            start = int(label[1], 16)
            continue
        ins = re.match(r"^\s*([0-9a-f]+):\s+(\S+)\s*(.*)", line)
        if not ins:
            continue
        pc, op, args = int(ins[1], 16), ins[2], ins[3].split("//")[0].strip()
        hs.check(name and pc == start + 4*len(blocks[name]) and op != "<unknown>", "noncontiguous ARM64 code")
        # In these five bodies x19 is CPU* until the stack restore in each epilogue.
        if op == "mov" and args == "x19, x0":
            hs.check(name not in saved, "repeated state assignment")
            saved.add(name)
        elif not op.startswith("st") and (re.match(r"[xw]19,", args) or
                                          (op == "ldp" and ", x19," in args)):
            hs.check(op == "ldp" and ", x19, [sp," in args, "unexpected x19 assignment")
        hs.check(not re.search(r"\[x19[^\]]*\](?:!|,)", args), "x19 writeback")
        kind = classify(op, args)
        if kind.startswith(("load_", "store_")):
            hs.check(name in saved, "access before CPU pointer")
        blocks[name][pc] = kind
    hs.check(saved == set(sizes) and all(4*len(blocks[n]) == size for n, size in sizes.items()),
             "incomplete code or missing CPU pointer")
    return blocks


def disassemble(lib):
    hs.check(archive.digest(lib) == SHA, "need the unstripped joined library")
    tools = archive.toolchain()

    def run(tool, *flags):
        return subprocess.check_output([tools / tool, *flags, lib.resolve()],
                                       text=True, stderr=subprocess.PIPE)

    hs.check("Build ID: " + BUILD in run("llvm-readelf", "-n"), "Build ID mismatch")
    text = run("llvm-objdump", "--no-show-raw-insn", "--disassemble-symbols="+",".join(SIZES))
    return parse_dump(text, SIZES)


def metrics(c):
    loads = sum(v for k, v in c.items() if k.startswith("load_"))
    stores = sum(v for k, v in c.items() if k.startswith("store_"))
    total = sum(c.values())
    hs.check(total, "empty sample group")
    return dict(total=total, state=loads+stores, state_pct=hs.pct(loads+stores, total),
                loads=loads, stores=stores,
                **{k: c["load_"+k]+c["store_"+k] for k in ("gpr", "eip_flags", "fpu_and_segments", "xmm")},
                fp_arithmetic_compare=c["fp_arithmetic_compare"], sync_opcode=c["sync_opcode"])


def report(lines, blocks):
    meta, guests = {}, Counter()
    sites = {name: Counter(code.values()) for name, code in blocks.items()}
    hits = {name: Counter() for name in blocks}
    total = workers = 0
    for row, _ in hs.samples(lines, meta):
        hs.check(row["event_type"] == hs.EVENT, "wrong sample event")
        total += 1
        lib, pc = hs.frame(row)
        name = row["symbol"]
        if lib != hs.GAME or not hs.GUEST.fullmatch(name):
            continue
        guests[name] += 1
        if name in blocks:
            hs.check(pc in blocks[name], "sample PC outside the matched symbol")
            hits[name][blocks[name][pc]] += 1
            workers += hs.group(row["thread_name"]) == "guest_workers"
    hs.check(meta.get("app_package_name") == "com.gta4recomp.fold8" and
             meta.get("trace_offcpu") == "false" and meta.get("event_type") == hs.EVENT and
             meta.get("lost_count") == "0" and int(meta["sample_count"]) == total,
             "wrong or incomplete profile")
    hs.check(set(dict(guests.most_common(len(blocks)))) == set(blocks), "different hottest functions")
    pcs = metrics(sum(hits.values(), Counter()))
    return dict(event=hs.EVENT, library_sha256=SHA, build_id=BUILD,
                process_samples=total, lifted_samples=sum(guests.values()),
                selected_worker_samples=workers, selected_process_pct=hs.pct(pcs["total"], total),
                state_process_pct=hs.pct(pcs["state"], total),
                sites=metrics(sum(sites.values(), Counter())), samples=pcs,
                functions={name: dict(sites=metrics(sites[name]), samples=metrics(hits[name]))
                           for name in sorted(blocks)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("samples", type=Path, help="simpleperf report-sample --show-callchain")
    parser.add_argument("--lib", required=True, type=Path, help="unstripped joined libgta4recomp.so")
    args = parser.parse_args()
    try:
        blocks = disassemble(args.lib)
        with args.samples.open(encoding="utf-8") as src:
            result = report(src, blocks)
    except hs.Invalid as exc:
        parser.error(str(exc))
    except (OSError, KeyError, ValueError, subprocess.SubprocessError):
        parser.error("check profile, symbols and ANDROID_NDK_HOME")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
