"""Measure instructions along validated CE paths, independent of host timing."""
import argparse
from collections import Counter, defaultdict
import csv
from functools import lru_cache
from pathlib import Path
import re

import ce_cases as ce
import ce_aot as aot
import ce_jit as jit

KEYS = ("eax", "esp", "out", "st0", "memory", "gprs", "xmm")
FP = {"fmul", "fadd", "fsub", "fdiv", "fsqrt", "fcmp", "fcmpe", "fmadd", "fmsub"}
COLUMNS = ("total", "state_r", "state_w", "guest", "stack", "other_mem", "branch",
           "fp", "add_sub", "nop", "rest", "gpr", "flags_ip", "xmm", "other_state",
           "overwritten", "calls", "indexed", "eor", "tso", "bytes_r", "bytes_w")


def validate(name, expected, actual):
    for key in KEYS:
        if key not in expected and key == "st0" and key not in actual:
            continue
        if key not in expected or key not in actual or expected[key] != actual[key]:
            raise ValueError(f"{name}: x86 mismatch in {key}")


def x86_calls(image, path):
    from capstone import Cs, CS_ARCH_X86, CS_MODE_32
    decoder = Cs(CS_ARCH_X86, CS_MODE_32)
    calls = []
    for pc, target in zip(path, path[1:]):
        offset = pc - ce.BASE
        op = next(decoder.disasm(image[offset:offset+15], pc, count=1))
        if op.mnemonic == "call":
            calls.append(target)
    return calls


def check_calls(trace, expected, entries):
    calls = [entries.get(trace[i+1][0]) for i, (_, word, _) in enumerate(trace[:-1])
             if decode(word)[0] in ("bl", "blr")]
    if calls != expected:
        raise ValueError(f"call targets differ from x86: {calls} vs {expected}")


def exclusive(trace, entry, entries):
    """Split a validated trace at BL and RET. Charge BL to the caller."""
    split = defaultdict(list)
    calls = Counter({entry: 1})
    stack = [entry]
    for i, step in enumerate(trace):
        if not stack:
            raise ValueError("early return")
        split[stack[-1]].append(step)
        op = decode(step[1])[0]
        if op in ("bl", "blr"):
            stack.append(entries[trace[i+1][0]])
            calls[stack[-1]] += 1
        elif op == "ret":
            stack.pop()
    if stack:
        raise ValueError("missing return")
    return [dict(va=f"{va:08X}", entries=calls[va], total=len(steps))
            for va, steps in split.items()]


@lru_cache(maxsize=1)
def decoder():
    from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
    return Cs(CS_ARCH_ARM64, CS_MODE_ARM)


@lru_cache(maxsize=50000)
def decode(word):
    _, _, mnemonic, args = next(decoder().disasm_lite(word.to_bytes(4, "little"), 0))
    return mnemonic, args


def region(addr, native, flat=False):
    if native:
        if aot.CPU <= addr < aot.CPU + 0x41000:
            return "state"
        if aot.MEM <= addr < aot.CPU or (flat and ce.BASE <= addr < ce.RETURN):
            return "guest"
        if aot.SP - 65536 <= addr < aot.SP:
            return "stack"
    else:
        if ce.BASE <= addr < ce.RETURN:
            return "guest"
        if jit.FRAME <= addr < jit.FRAME + 65536:
            return "state"
        if jit.STACK - 65536 <= addr < jit.STACK:
            return "stack"
    return "other_mem"


def state_field(addr, native):
    if native:
        off = addr - aot.CPU
        if off < 32:
            return "gpr"
        if off < 64:
            return "flags_ip"
        if 144 <= off < 272:
            return "xmm"
    return "other_state"


def metrics(trace, native, flat=False):
    # A multi-register load/store is one instruction. Attribute a spanning
    # instruction to its lowest address. Track overwritten state per byte.
    result = Counter(total=len(trace))
    last = {}
    unread = Counter()
    for i, (_, word, mem) in enumerate(trace):
        op, args = decode(word)
        if mem:
            areas = {region(addr, native, flat) for _, addr, _ in mem}
            kinds = {kind for kind, _, _ in mem}
            if len(areas) != 1 or len(kinds) != 1:
                raise ValueError("ambiguous data access")
            area, kind = areas.pop(), kinds.pop()
            if area == "state":
                result[state_field(min(addr for _, addr, _ in mem), native)] += 1
                area = "state_" + kind
                for _, addr, size in mem:
                    for byte in range(addr, addr + size):
                        if byte in last:
                            prev = last.pop(byte)
                            if kind == "w":
                                unread[prev] -= 1
                        if kind == "w":
                            last[byte] = i
                            unread[i] += 1
            if area == "guest" and re.search(r"\[x\d+, [xw]\d+", args):
                result["indexed"] += 1
            if op.startswith(("ldap", "ldar", "stlur", "stlr")):
                result["tso"] += 1
            result["bytes_" + kind] += sum(size for _, _, size in mem)
            result[area] += 1
        elif op in ("b", "bl", "br", "blr", "ret", "cbz", "cbnz", "tbz", "tbnz") or op.startswith("b."):
            result["branch"] += 1
            if op in ("bl", "blr"):
                result["calls"] += 1
        elif op in FP:
            result["fp"] += 1
        elif op in ("add", "adds", "sub", "subs"):
            result["add_sub"] += 1
        elif op == "nop":
            result["nop"] += 1
        else:
            result["rest"] += 1
            result["eor"] += op == "eor"
    result["overwritten"] = sum(n == 0 for n in unread.values())
    if sum(result[k] for k in COLUMNS[1:11]) != result["total"]:
        raise ValueError("broken attribution")
    return {key: result[key] for key in COLUMNS}


def write_csv(file, rows):
    with file.open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def listing(path, trace, native):
    """Keep translated instructions outside the repository with private dumps."""
    if path.resolve().is_relative_to(jit.ROOT):
        raise ValueError("use an external directory for listings")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        for i, (pc, word, mem) in enumerate(trace, 1):
            _, _, op, args = next(decoder().disasm_lite(word.to_bytes(4, "little"), pc))
            accesses = " ".join(f"{kind}{size} {region(addr, native)}@{addr:x}"
                                for kind, addr, size in mem)
            print(f"{i:5} {pc:012x}  {word:08x}  {op:8} {args:40} {accesses}".rstrip(), file=file)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--listings", type=Path)
    for key in ("exe", "previous", "off", "use", "samples", "dumps", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    opt = parser.parse_args()
    image = jit.read_image(opt.exe)
    if (opt.dumps / "image").read_bytes() != image:
        raise ValueError("wrong input image")
    tests = ce.cases()
    refs = {c["name"]: ce.reference(c, image) for c in tests}
    calls = {name: x86_calls(image, ref["path"]) for name, ref in refs.items()}
    summary = {c["name"]: dict(case=c["name"], va=f'{c["va"]:08X}', x86=refs[c["name"]]["count"])
               for c in tests}
    rows, parts, paths = [], [], defaultdict(list)
    for version in ("previous", "off", "use", "fex11", "fex01", "fex10"):
        native = not version.startswith("fex")
        if native and aot._library(getattr(opt, version))[0] != version:
            raise ValueError(f"wrong library for {version}")
        if native:
            symbols = aot._library(getattr(opt, version))[1]
            entries = {address: int(k[2:], 16) for k, (address, _) in symbols.items()
                       if re.fullmatch("L_[0-9A-F]{8}", k)}
        for case in tests:
            name = case["name"]
            if native:
                answer = aot.run(case, image, getattr(opt, version))
                if version == "previous":
                    paths[case["va"]].extend(answer["path"])
            else:
                dump = opt.dumps / f"{name}-{version[-2:]}.bin"
                answer = jit.run(case, image, dump)
                entries = {host: va for va, host in jit.read_dump(dump)[0].items()}
            validate(f"{version}/{name}", refs[name], answer)
            check_calls(answer["trace"], calls[name], entries)
            if calls[name] and version in ("use", "fex11"):
                parts.extend(dict(case=name, version=version, **row)
                             for row in exclusive(answer["trace"], case["va"], entries))
            if opt.listings and version in ("use", "fex11"):
                listing(opt.listings / f"{name}-{version}.txt", answer["trace"], native)
            summary[name][version] = answer["count"]
            rows.append(dict(case=name, version=version, **metrics(answer["trace"], native)))
    counts = aot.overlap(opt.previous, opt.samples, paths)
    coverage = [dict(va=name[2:], matched=pair[0], samples=pair[1]) for name, pair in counts.items()]
    opt.out.mkdir(parents=True, exist_ok=True)
    write_csv(opt.out / "ce-paths.csv", list(summary.values()))
    write_csv(opt.out / "ce-ops.csv", rows)
    write_csv(opt.out / "ce-calls.csv", parts)
    write_csv(opt.out / "ce-coverage.csv", coverage)
    print(f"{len(tests)} cases, {len(rows)} matches, {sum(x[0] for x in counts.values())} / "
          f"{sum(x[1] for x in counts.values())} previous PC samples")


if __name__ == "__main__":
    main()
