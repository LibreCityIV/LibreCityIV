"""Summarize Fold8 simpleperf report-sample --show-callchain.

Each sample counts once by its top PC. Group percentages use that group's
sample count except process_pct. The DXVK subset overlaps those groups.
Match the symbols of the game library to this recording before exporting.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import NamedTuple

from port_codegen import LEAVES

GAME = "libgta4recomp.so"
DXVK = "libdxvk_d3d9.so"
EVENT = "cpu-clock:u"
REVIEWED = {"L_" + x for x in LEAVES}
GUEST = re.compile(r"L_[0-9A-F]{8}")
DISPATCH = re.compile(r"(?:gta4_dispatch_ic_slow|lookup_lifted_fn|dispatch(?:_slow|_jmp)?)(?:\.llvm\.\d+)?")


class Layout(NamedTuple):
    build: str
    wait_call: int
    spin: int
    clock_plt: int


# NDK r28c llvm-objdump -dC. Presenter::waitUntilFrameTargetTime calls Sleep::sleep.
# The final polling loop spans 12 instructions including BL clock_gettime@plt.
# See evidence/batch-gpu.md and evidence/joined.md. Both pre-strip and APK hashes.
OLD = Layout("cadence", 0x30C8C4, 0x472780, 0x52EC80)
NEW = Layout("joined", 0x30EDF8, 0x4752FC, 0x5317F0)
LIBRARIES = {
    "84d603f807cb60cf9f8413ee83f32a6fb0bcaaf7a6f823b56e7724027ae00963": OLD,
    "d46a3df55c3cdb62d2c5422b599ce67e919d1d9fcea62a02041b8e7ff1cac8d2": OLD,
    "f3e0e47086dbff4d8d0904aee6f4c37481d2d28dca0eacab2ac5f9ada80fca0c": NEW,
    "34ac6678ccae5abf8244156b75bb0f4150a914163d6b11942382caddbdb6af04": NEW,
}


def group(name):
    if name in ("GTA4_Main", "GTA4_Render", "dxvk-frame", "dxvk-cs"):
        return name
    if name.startswith("GTA4_W32_"):
        return "guest_workers"
    if name.startswith("dxvk-"):
        return "dxvk_other"
    if name.startswith(("GTA4_Audio", "AAudio")):
        return "audio"
    return "other"


class Invalid(ValueError):
    """Diagnostic containing only a fixed explanation, safe for the CLI."""


def check(ok, reason="malformed sample"):
    if not ok:
        raise Invalid(reason)


def field(record, text):
    key, sep, value = text.partition(": ")
    check(sep and key not in record)
    record[key] = value


def frame(record):
    addr = record["vaddr_in_file"]
    check(re.fullmatch(r"(?:0x)?[0-9A-Fa-f]{1,16}", addr))
    return record["file"].rsplit("/", 1)[-1], int(addr, 16)


def samples(lines, meta, *, caller_frame=frame):
    state = None
    for line in lines:
        text = line.rstrip("\r\n")
        if not text:
            continue
        if text == "meta_info:":
            check(state is None)
            state = "meta"
        elif text in ("sample:", "lost_situation:"):
            check(state in ("meta", "row"))
            if state == "row":
                if caller is not None:
                    chain.append(caller_frame(caller))
                yield row, chain
            state = "row" if text == "sample:" else "end"
            row, chain, caller = {}, [], None
        elif state in ("meta", "end"):
            field(meta, text.strip())
        elif state == "row" and text == "  callchain:":
            check(caller is None)
            caller = {}
        elif state == "row" and text.startswith("    "):
            check(caller is not None)
            if text.startswith("    vaddr_in_file: ") and caller:
                chain.append(caller_frame(caller))
                caller = {}
            field(caller, text[4:])
        else:
            check(state == "row" and caller is None and text.startswith("  "))
            field(row, text[2:])
    check(state == "end", "incomplete sample report")


def pct(n, total):
    return round(100*n/total, 4)


def summarize(counts, hot, total, top):
    n = counts["samples"]
    return dict(samples=n, process_pct=pct(n, total),
                lifted=counts["lifted"], lifted_pct=pct(counts["lifted"], n),
                leaves=counts["leaves"], leaves_pct=pct(counts["leaves"], n),
                dispatch=counts["dispatch"], dispatch_pct=pct(counts["dispatch"], n),
                native_prefix=counts["native"], native_prefix_pct=pct(counts["native"], n),
                distinct_lifted=len(hot), top100_lifted=sum(v for _, v in hot.most_common(100)),
                hottest_lifted=dict(hot.most_common(top)))


def analyze(lines, sha):
    """Self samples by PC. Only the DXVK wait estimate also inspects caller PCs."""
    layout = LIBRARIES.get(sha)
    check(layout, "unsupported DXVK binary")
    meta = {}
    counts, hot = defaultdict(Counter), defaultdict(Counter)
    tids, covered = set(), Counter()
    start, end = None, 0
    wait = clock = chains = 0
    for row, chain in samples(lines, meta):
        check(row["event_type"] == EVENT and row["thread_name"])
        lib, pc = frame(row)
        name = row["symbol"]
        kind = group(row["thread_name"])
        stamp = int(row["time"])
        start = stamp if start is None else min(start, stamp)
        end = max(end, stamp)
        if kind == "GTA4_Main":
            tids.add(int(row["thread_id"]))
        if kind == "dxvk-frame":
            chains += bool(chain)
            # NDK simpleperf adjusts non-leaf return PCs by -2 on this capture.
            # Accept call PC, adjusted PC and the unadjusted return PC only.
            caller = any(libname == DXVK and va-layout.wait_call in (0, 2, 4)
                         for libname, va in chain)
            if caller:
                # libc and vDSO are proxies for time queries, not resolved system symbols.
                wait += 1
                clock += (lib in ("libc.so", "[vdso]") or
                          (lib == DXVK and (0 <= pc-layout.spin < 48 or
                                            0 <= pc-layout.clock_plt < 16)))
        for key in ("process", kind):
            tally = counts[key]
            tally["samples"] += 1
            if lib != GAME:
                continue
            tally["game"] += 1
            if not name or name.startswith(("*", "[", "unknown", "0x", "??")):
                tally["unresolved"] += 1
            if GUEST.fullmatch(name):
                tally["lifted"] += 1
                hot[key][name] += 1
                if name in REVIEWED:
                    tally["leaves"] += 1
                    if key == "process":
                        covered[name] += 1
            elif DISPATCH.fullmatch(name):
                tally["dispatch"] += 1
            elif name.startswith("gta4_native_"):
                tally["native"] += 1
    all_pc = counts["process"]
    total = all_pc["samples"]
    check(meta.get("app_package_name") == "com.gta4recomp.fold8" and
          meta.get("trace_offcpu") == "false" and meta.get("event_type") == EVENT,
          "wrong package or sample type")
    check(meta.get("lost_count") == "0" and int(meta["sample_count"]) == total and
          start is not None and end > start, "incomplete or lost samples")
    check(len(tids) == 1 and counts["GTA4_Main"]["lifted"] and
          not all_pc["unresolved"], "require one main thread and symbolized game library")
    check(chains and wait, "no matching DXVK frame wait, check binary and --show-callchain")
    return dict(event=EVENT, span_s=round((end-start)/1e9, 6),
                game_library_samples=all_pc["game"], unresolved_game_samples=all_pc["unresolved"],
                reviewed_leaf_count=len(REVIEWED), sampled_leaves=dict(sorted(covered.items())),
                process=summarize(all_pc, hot["process"], total, 15),
                threads={k: summarize(c, hot[k], total, 5)
                         for k, c in sorted(counts.items()) if k != "process"},
                dxvk=dict(build=layout.build, library_sha256=sha, frame_with_chain=chains,
                          wait_chain=wait, wait_process_pct=pct(wait, total),
                          spin_plt_libc_vdso_in_wait=clock, spin_plt_libc_vdso_process_pct=pct(clock, total)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("samples", help="report-sample output, or - for stdin")
    parser.add_argument("--dxvk", type=Path, required=True, help="exact DXVK library for this APK")
    args = parser.parse_args()
    try:
        sha = hashlib.sha256(args.dxvk.read_bytes()).hexdigest()
        if args.samples == "-":
            result = analyze(sys.stdin, sha)
        else:
            with Path(args.samples).open(encoding="utf-8") as src:
                result = analyze(src, sha)
    except Invalid as exc:
        parser.error(str(exc))
    except (ValueError, KeyError, OSError):
        parser.error("cannot read sample report or DXVK library")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
