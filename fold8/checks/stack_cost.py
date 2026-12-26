"""Count user CPU samples by observed CE stack. Never export raw stack text."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import ce_cfg
import host_samples as hs

# Freeze the ten transfer-promotion candidates so later codegen edits do not
# change the reference. These are sample locations, not expected savings.
CANDIDATES = {"L_" + x for x in (
    "01153270", "01199040", "0123DB80", "0101FE90", "0123F600",
    "011FD0A0", "0147E600", "010F5C80", "01459EE0", "010D98E0")}
GJK = "L_01199040"
CHILD = "L_01153270"


def unique_types(tables):
    owners = defaultdict(set)
    for table in tables:
        for method in table["methods"]:
            owners["L_" + method[2:]].add(table["class_name"])
    return {k: next(iter(names)) for k, names in owners.items() if len(names) == 1}


def symbol(row):
    lib, _ = hs.frame(row)
    if lib != hs.GAME:
        return None
    name = row["symbol"]
    hs.check(name and not name.startswith(("*", "[", "unknown", "0x", "??")),
             "missing game symbols")
    return name


def analyze(lines, tables=None):
    owners = unique_types(ce_cfg.runtime_tables() if tables is None else tables)
    hs.check(owners.get(GJK) == ".?AVGjkPairDetector@rage@@", "unexpected CE mapping")
    groups, nearest, heads = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    meta, main = {}, set()
    for row, callers in hs.samples(lines, meta, caller_frame=symbol):
        hs.check(row["event_type"] == hs.EVENT and row["thread_name"])
        group = hs.group(row["thread_name"])
        if group == "GTA4_Main":
            main.add(row["thread_id"])
        pc = symbol(row)
        stack = [pc, *callers]
        owner = next((owners[x] for x in stack if x in owners), None)
        counts = groups[group]
        counts["samples"] += 1
        counts["has_caller"] += bool(callers)
        counts["candidate_pc"] += pc in CANDIDATES
        counts["gjk_stack"] += GJK in stack
        counts["gjk_pc"] += pc == GJK
        counts["child_pc"] += pc == CHILD
        counts["child_pc_gjk_parent"] += pc == CHILD and callers[:1] == [GJK]
        counts["target_pc"] += bool(pc and pc.startswith("fold_batch::target("))
        counts["const_pc"] += pc == "gta4_d3d9_set_shader_const_f"
        if owner:
            nearest[group][owner] += 1
        if GJK in stack and pc and hs.GUEST.fullmatch(pc):
            heads[group][pc] += 1
    total = sum(g["samples"] for g in groups.values())
    hs.check(meta.get("app_package_name") == "com.gta4recomp.fold8" and
             meta.get("trace_offcpu") == "false" and meta.get("event_type") == hs.EVENT and
             meta.get("lost_count") == "0" and int(meta["sample_count"]) == total and
             len(main) == 1 and groups["GTA4_Main"]["has_caller"], "invalid callchain profile")
    result = {}
    for key in ("GTA4_Main", "GTA4_Render", "guest_workers"):
        g = groups[key]
        hs.check(g["has_caller"], "missing thread callchains")
        result[key] = dict(g, nearest_unique_samples=nearest[key].total(),
                           nearest_unique_top=dict(nearest[key].most_common(8)),
                           gjk_top_pc=dict(heads[key].most_common(5)))
    return dict(process_samples=total, candidates=sorted(CANDIDATES),
                candidate_pc=sum(g["candidate_pc"] for g in groups.values()),
                gjk_stack=sum(g["gjk_stack"] for g in groups.values()), groups=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("samples", type=Path)
    args = parser.parse_args()
    try:
        tables = ce_cfg.runtime_tables()
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    try:
        with args.samples.open() as stream:
            print(json.dumps(analyze(stream, tables), indent=2))
    except (OSError, KeyError, ValueError, TypeError):
        parser.error("check CE symbols, CPU event, threads, sample count and --show-callchain")
