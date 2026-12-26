"""Measure and stage reviewed Fold8 CE leaves. Compile trusted lift output only."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import re
import statistics
import subprocess
import tempfile

import ce

# Pin the full lifted definition by address rather than weighted chunk number, including
# instruction comments. A new translation of a leaf needs a fresh review.
LEAVES = {
    "010BEBB0": "8d797f9f229edd630c09daee4e45faca7f65c0e8c541fb92fa441ec495e201d2",
    "01474560": "6e1bbcb12f619e0b3df123f7baf787cfd0a395d3ff302b5bbebdeb802f27044c",
    "0144C8A0": "21779bda2b09fc80b0c76d9474d89be36bd1b4fd1820d87aae6a76a9ad9fcbf0",
    "0166AD30": "f00b6d91551bae6b5608c517c4e37fe39f5084523d046bae903292ae3fc4d9a9",
    "010C0BD0": "53b5feaba1fb4fade2ccc5d1375d8541c15a9170391f416db7f93bd447d3dbe6",
    "00F48750": "456f142d823ea0e33286f98339de09e66ba673f7f1975648bced35df1c819b35",
    "011C7580": "3b1053ca72c6c6b65ad6c27f9400ea367e70bda97ef15352676a4950a7b3a45a",
    "015B5D20": "a13a5326d8d5d55225331a275cef97e7d03a8264fb8d5f68dafb4d58785692ac",
    "014318E0": "5ee15e78d4ab2f9e5cd2d40857789fc8090cd74acb08365dde2995384353d82a",
    "011C74B0": "8eed749ea661c655bfe701ccecf01db6e22ac55db0836ff480e724c6f748af95",
    "015D01E0": "e495e0105fed50b5632bf46dd3a20e287161bffa8dbb21f8d4783faab8a76b8d",
    "00F4E020": "f357d19eae5d57858014538a0fd9c8134c58ad674bece17ca36e716217859fda",
}
CORE = ce.ROOT / "runtime/core"
REGISTER = re.compile(r"\bc->(xmm\[[0-7]\]|e[acd]x\b|esp\b)")
# Match whole emitted statements. Opcode comments and an identifier list alone
# would allow arithmetic between parenthesized loads, changing NaN payloads.
GPR = r"c->e[acd]x"
XMM = r"c->xmm\[[0-7]\]"
WORD = r"0x[0-9A-Fa-f]{8}u"
ADDR = rf"\((?:{GPR}|c->esp)(?: \+ {WORD})?\)"
MOVE = re.compile("|".join((
    r"uint8_t \* const _gta4_m = g_gta4_mem_base",
    r"\(void\)_gta4_m",
    rf"{GPR} = {GPR}",
    rf"{GPR} = \(uint32_t\)\((?:{GPR}|rd32\({ADDR}\)|\(rd8\({ADDR}\)\))\)",
    rf"SET8L\({GPR}, rd8\({ADDR}\)\)",
    rf"wr8\({ADDR}, R8L\({GPR}\)\)",
    rf"wr32\({ADDR}, (?:{GPR}|{WORD})\)",
    rf"{XMM}\.f32\[0\] = {XMM}\.f32\[0\]",
    rf"sse_load_ss\(&{XMM}, rdss\({ADDR}\)\)",
    rf"wrss\({ADDR}, {XMM}\.f32\[0\]\)",
)))


def local_body(body):
    """Promote only registers used by one pinned straight-line leaf."""
    opcodes = set(re.findall(r"/\* [0-9A-F]{8}: (\w+)", body))
    if opcodes - {"mov", "movzx", "movss", "ret"}:
        raise ValueError("register leaves must contain only moves and a return")
    statements = re.sub(r"/\*[^\n]*?\*/", "", body).strip()
    tail = re.search(r"c->esp \+= (?:4|8|16); return;\Z", statements)
    if not tail:
        raise ValueError("expected a terminal return with reviewed stack adjustment")
    prefix = statements[:tail.start()].strip()
    if (not prefix.endswith(";") or
            any(not MOVE.fullmatch(s.strip()) for s in prefix[:-1].split(";"))):
        raise ValueError("arithmetic or unsupported operation in register leaf")
    fields = {}

    def local(match):
        name = match[1]
        return fields.setdefault(name, "reg_" + name.replace("[", "").replace("]", ""))

    code = REGISTER.sub(local, statements[:-len("return;")])
    load = [f"{'XMM' if k.startswith('xmm') else 'uint32_t'} {v} = c->{k};" for k, v in fields.items()]
    store = [f"c->{k} = {v};" for k, v in fields.items()]
    return "\n    ".join([*load, code.strip(), *store, "return;"])


def reviewed_leaf(src, va, fingerprint):
    start = f"void L_{va}(CPU * __restrict c)\n{{"
    if src.count(start) != 1:
        raise ValueError(f"{va}: expected exactly one definition")
    begin = src.index(start)
    end = src.index("\n}", begin) + 2
    original = src[begin:end]
    if hashlib.sha256(original.encode()).hexdigest() != fingerprint:
        raise ValueError(f"{va}: lifted function changed")
    return original


def replace_leaf(src, va, fingerprint):
    original = reviewed_leaf(src, va, fingerprint)
    start = original.split("{", 1)[0] + "{"
    modified = start + "\n    " + local_body(original[len(start):-2]) + "\n}"
    return src.replace(original, modified, 1), original, modified


def host_check(pairs, tmp, timings):
    # The fixture sets valid 32-bit guest addresses for these calling conventions.
    # No header edits, masking, or substitute accessors.
    bodies = ['#define GTA4_USE_LOCAL_MEM 1', '#include "cpu.h"', '#include "cpu_fpu_ext.h"']
    entries = []
    for va, base, local in pairs:
        for label, src in (("base", base), ("local", local)):
            bodies.append(src.replace(f"void L_{va}(", f"void {label}_{va}(", 1))
        entries.append(f'{{"{va}", base_{va}, local_{va}}},')
    (tmp / "leaves.c").write_text("\n".join(bodies))
    (tmp / "pairs.inc").write_text("\n".join(entries))
    cc = ["clang", "-std=c11", "-DGTA4_FOLD8_CE=1", "-I", tmp, "-I", CORE,
          Path(__file__).with_name("port_leaves.c"), "-o", tmp / "host"]
    for opt, mode in (("-O1", "off"), ("-O1", "on"), ("-O2", "off"), ("-O2", "on")):
        print("host", opt, "fp-contract", mode, flush=True)
        subprocess.run([*cc, opt, "-ffp-contract=" + mode, "-fsanitize=address,undefined",
                        "-fno-sanitize-recover=all"], check=True)
        subprocess.run([tmp / "host"], check=True, timeout=30)
    if timings:
        subprocess.run([*cc, "-O2", "-ffp-contract=on", "-DREGISTER_TIMINGS=1"], check=True)
        samples = subprocess.check_output([tmp / "host"], text=True, timeout=60)
        print("host ns/call with reset, median [min,max] of 12 pairs, 250000 calls per sample")
        for va, _, _ in pairs:
            rows = [list(map(float, s.split()[2:])) for s in samples.splitlines() if s.startswith(va + " ")]
            if len(rows) != 12:
                raise ValueError(f"{va}: incomplete benchmark")
            print(va, *[f"{label}={statistics.median(v):.2f} [{min(v):.2f},{max(v):.2f}]"
                        for label, v in zip(("empty", "base", "local"), zip(*rows))],
                  f"smaller={sum(local < base for _, base, local in rows)}/12")


def locate_leaves(paths, reviewed=None):
    """Chunk weights change when the CFG grows. Require exactly one definition per VA."""
    if reviewed is None:
        reviewed = LEAVES
    found = {}
    pattern = re.compile(rb"void L_([0-9A-F]{8})\(CPU \* __restrict c\)\n\{")
    for path in paths:
        for name in pattern.findall(path.read_bytes()):
            va = name.decode("ascii")
            if va in reviewed:
                if va in found:
                    raise ValueError(f"{va}: duplicate definition")
                found[va] = path
    if missing := reviewed.keys() - found.keys():
        raise ValueError(f"missing reviewed functions: {sorted(missing)}")
    return found


def prepare(chunks, out, addresses, *, timings=False):
    """Create standalone copies of the changed units. Always retest the selected pairs."""
    if (chunks.parent / "complete").read_text().strip() != ce.CE_SHA256:
        raise ValueError("expected the Fold8 CE lift")
    out.mkdir(mode=0o700)
    replacements = {}
    pairs = []
    locations = locate_leaves(chunks.glob("gta4_chunk_*.c"))
    for va, fingerprint in LEAVES.items():
        if va not in addresses:
            raise ValueError(f"{va}: missing dispatch entry")
        path = locations[va]
        source = replacements.get(path, path)
        rewritten, original, modified = replace_leaf(source.read_text(), va, fingerprint)
        pairs.append((va, original, modified))
        dest = out / path.name
        dest.write_text(rewritten)
        replacements[path] = dest
    with tempfile.TemporaryDirectory() as work:
        host_check(pairs, Path(work), timings)
    return replacements


def symbols(ndk, obj):
    text = subprocess.check_output([ndk / "llvm-nm", "-S", "--defined-only", obj], text=True)
    return {va: int(size, 16) for size, va in re.findall(
        r"\b([0-9a-fA-F]+) T L_([0-9A-F]{8})$", text, re.M)}


def compare(ndk, baseline, local, sources):
    before = after = 0
    locations = locate_leaves(sources)
    for va in LEAVES:
        name = locations[va].with_suffix(".o").name
        a, b = symbols(ndk, baseline / name), symbols(ndk, local / name)
        if a.keys() != b.keys() or va not in a:
            raise ValueError(f"{va}: changed ARM64 symbol set")
        if b[va] >= a[va]:
            raise ValueError(f"{va}: no size reduction ({a[va]} -> {b[va]})")
        print(f"{va} {a[va]} -> {b[va]} bytes")
        before += a[va]
        after += b[va]
    print(f"selected ARM64 symbols: {before} -> {after} bytes ({after-before:+d})")


def measure(chunks, ndk, jobs, timings):
    from ce_toolchain import compile_flags
    table = (chunks / "gta4_lifted_table.c").read_text()
    addresses = set(re.findall(r"^    \{ 0x([0-9A-F]{8})u, L_\1 \},$", table, re.M))
    with tempfile.TemporaryDirectory() as work:
        base, local = Path(work) / "base", Path(work) / "local"
        base.mkdir()
        sources = prepare(chunks, local, addresses, timings=timings)
        for opt in ("1", "2"):
            print(f"NDK -O{opt}", flush=True)
            flags = compile_flags(chunks, opt)

            def compile_unit(path):
                target = local if path.parent == local else base
                subprocess.run([ndk / "aarch64-linux-android29-clang", *flags, "-c", path,
                                "-o", target / (path.stem + ".o")], check=True)

            with ThreadPoolExecutor(max_workers=jobs) as pool:
                list(pool.map(compile_unit, [*sources, *sources.values()]))
            compare(ndk, base, local, sources)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chunks", type=Path, required=True)
    parser.add_argument("--ndk-bin", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--timings", action="store_true", help="Also time unsanitized native calls on the host")
    options = parser.parse_args()
    measure(options.chunks.resolve(), options.ndk_bin, options.jobs, options.timings)
