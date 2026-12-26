"""Read-only screen for Liberty-style adjacent indexed draws in the eight CE traces."""
import argparse
import csv
from collections import Counter
import hashlib
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
RECORD = struct.Struct("<QQIIII48s16I")
BANK = 12 + (256 + 224) * 16
DIP = b"dev_draw_indexed_primitive"
REQUIRED = {b"state." + k for k in b"rt01 rt23 depth test viewport shader tex vb0".split()}
FIELDS = "draws indexed up adjacent changed_both geom_only geom_regs same_ib contiguous same_vb same_state same_regs uninterrupted binds repeated_bind float_calls vectors small_unambiguous same_small".split()
FIELDS += "focus_pairs packed_draws batches vb_bytes ib_bytes unique_vb_bytes unique_ib_bytes".split()
FIELDS += "unique_batches unique_batch_bytes repeat_savings staged_tokens getdata not_ready staged stage_multi stage_failed".split()


def need(ok, what):
    if not ok:
        raise ValueError(what)


def geometry_signature(state):
    # Ignore only IB identity/size and stream buffer/offset. Preserve strides,
    # frequencies, index format, vertex layout, shaders, textures and test state.
    result = state.copy()
    sh = state[b"state.shader"]
    result[b"state.shader"] = sh[:9] + sh[11:]
    for key in state:
        if key.startswith(b"state.vb"):
            result[key] = state[key][2::4] + state[key][3::4]
    return result


def same_registers(a, b, regs):
    return regs[a["offset"]+12:a["offset"]+BANK] == regs[b["offset"]+12:b["offset"]+BANK]


def classify(a, b, regs):
    """Count nested, necessary conditions. Even the last one cannot authorize a merge."""
    tests = ["adjacent"]
    x, y = a["args"], b["args"]
    left, right = a["state"], b["state"]
    ib = left[b"state.shader"][9:12]
    if (x[0] == y[0] and ib[0] != right[b"state.shader"][9]
            and left[b"state.vb0"][0] != right[b"state.vb0"][0]):
        tests.append("changed_both")
        if geometry_signature(left) == geometry_signature(right):
            tests.append("geom_only")
            if same_registers(a, b, regs):
                tests.append("geom_regs")
    if not ib[0] or x[0] != y[0] or ib != right[b"state.shader"][9:12]:
        return tests
    tests.append("same_ib")
    if (x[2] != y[2] or x[5] + 3*x[6] != y[5] or ib[2] not in (101, 102)
            or (y[5] + 3*y[6]) * (2 if ib[2] == 101 else 4) > ib[1]):
        return tests
    tests.append("contiguous")
    for key in (b"state.vb0", b"state.vb4", b"state.vb8", b"state.vb12"):
        streams = left.get(key, ())
        if streams != right.get(key, ()) or any(f != 1 for f in streams[3::4]):
            return tests
    tests.append("same_vb")
    if left != right:
        return tests
    tests.append("same_state")
    if not same_registers(a, b, regs):
        return tests
    tests.append("same_regs")
    if b["clean"]:
        tests.append("uninterrupted")
    return tests


def focus(d):
    # Observed CE pass. Only single-stream, zero-based draws in this model.
    s, args = d["state"], d["args"]
    vb, sh = s[b"state.vb0"], s[b"state.shader"]
    return (args[2] == args[3] == args[5] == 0 and args[4] <= 65536
            and s[b"state.rt01"][1:4] == (1024, 1024, 114)
            and sh[1:4] == (448, 0xd7d68030, 0xc9880dc0)
            and sh[5:8] == (156, 0x7d770fca, 0x3b27af98)
            and sh[9] and sh[11] == 101 and 6 * args[6] <= sh[10]
            and vb[0] and vb[1:4] == (0, 36, 1) and not any(vb[4::4])
            and not any(k in s for k in (b"state.vb4", b"state.vb8", b"state.vb12")))


def pack(counts, runs, staged):
    # Greedy segmentation of consecutive draws. No buffer contents available.
    seen_vb, seen_ib = set(), set()
    batches = set()
    for run in runs:
        group = []
        vertices = 0
        for draw in [*run, None]:
            if draw is None or vertices + draw["args"][4] > 65536 or len(group) == 64:
                if len(group) >= 2:
                    counts["batches"] += 1
                    counts["packed_draws"] += len(group)
                    key = []
                    for d in group:
                        vb = d["state"][b"state.vb0"][0], 36 * d["args"][4]
                        ib = d["state"][b"state.shader"][9], 6 * d["args"][6]
                        counts["vb_bytes"] += vb[1]
                        counts["ib_bytes"] += ib[1]
                        seen_vb.add(vb)
                        seen_ib.add(ib)
                        key.append((vb, ib, d["state"][b"state.shader"][8]))
                    batches.add(tuple(key))
                group, vertices = [], 0
            if draw is not None:
                group.append(draw)
                vertices += draw["args"][4]
    counts["unique_vb_bytes"] = sum(size for _, size in seen_vb)
    counts["unique_ib_bytes"] = sum(size for _, size in seen_ib)
    counts["unique_batches"] = len(batches)
    counts["unique_batch_bytes"] = sum(v[1] + i[1] for batch in batches for v, i, _ in batch)
    counts["repeat_savings"] = (counts["packed_draws"] - counts["batches"]
                                - sum(len(batch) - 1 for batch in batches))
    counts["staged_tokens"] = len(staged & {token for token, _ in seen_vb | seen_ib})


def study(data, regs, frame):
    counts = Counter()
    draws = []
    intervening = []
    last_ib = None
    pending = []
    staged = set()
    ended = False
    for i, row in enumerate(RECORD.iter_unpack(data), 1):
        tid, n, seq, hr, size = row[1:6]
        op = row[6].split(b"\0", 1)[0]
        need(not ended and (n, seq) == (frame, i) and size <= 16, "event order")
        args = row[7:7+size]
        if i == 1:
            need(op == b"frame.begin", "missing begin")
        if op == b"frame.end":
            need(not hr and args == (len(draws), 0), "incomplete capture")
            ended = True
        elif op.startswith(b"dev_draw_"):
            need(not hr and (op != DIP or len(args) == 7), "invalid draw")
            offset = len(draws) * BANK
            need(struct.unpack_from("<3I", regs, offset) == (len(draws)+1, 0, 0), "register gap")
            indexed = op == DIP and args[1] == 4 and args[4] > 0 and args[6] > 0
            counts["indexed"] += bool(indexed)
            counts["up"] += op.endswith(b"_up")
            # Compare two device snapshots only if this range was written once
            # between them. Equality is a hint, never permission to skip writes.
            if draws and draws[-1]["tid"] == tid:
                touched = Counter(i for lo, hi in pending for i in range(lo, hi))
                for lo, hi in pending:
                    if hi - lo <= 16 and all(touched[i] == 1 for i in range(lo, hi)):
                        counts["small_unambiguous"] += 1
                        start, end = offset + 12 + 16*lo, offset + 12 + 16*hi
                        counts["same_small"] += regs[start:end] == regs[start-BANK:end-BANK]
            pending.clear()
            draws.append(dict(args=args, state={}, indexed=indexed, offset=offset,
                              clean=not intervening, tid=tid, events=intervening))
            intervening = []
        elif op.startswith(b"state."):
            need(draws and not hr and op not in draws[-1]["state"] and tid == draws[-1]["tid"],
                 "invalid snapshot")
            draws[-1]["state"][op] = args
        else:
            intervening.append((op, tid, hr))
            if op == b"query_get_data":
                need(len(args) == 4, "query")
                counts["getdata"] += 1
                counts["not_ready"] += hr == 1
            elif op == b"stage_lock":
                need(len(args) == 7, "staging")
                counts["staged"] += 1
                counts["stage_multi"] += args[5] > 1
                counts["stage_failed"] += bool(hr & 0x80000000 or not args[6])
                staged.add(args[1])
            elif op == b"dev_set_indices":
                need(not hr and len(args) == 3, "index bind")
                counts["binds"] += 1
                counts["repeated_bind"] += args == last_ib
                last_ib = args
            elif op == b"set_shader_const_f":
                need(not hr and len(args) == 4, "float constants")
                ps, start, valid, size = args
                need(ps in (0, 1) and valid and size and start+size <= (224 if ps else 256), "range")
                lo = ps * 256 + start
                pending.append((lo, lo+size))
                counts["float_calls"] += 1
                counts["vectors"] += args[3]
    need(ended and len(regs) == BANK * len(draws), "frame size")
    for d in draws:
        need(REQUIRED <= d["state"].keys() and all(len(v) == 16 for k, v in d["state"].items()
             if k in REQUIRED or k.startswith(b"state.vb")), "missing draw state")
    runs = []
    for a, b in zip(draws, draws[1:]):
        if a["indexed"] and b["indexed"] and a["tid"] == b["tid"]:
            matched = classify(a, b, regs)
            counts.update(matched)
            if ("geom_regs" in matched and focus(a) and focus(b)
                    and b["events"] == [(b"dev_set_indices", a["tid"], 0),
                                         (b"dev_set_stream_source", a["tid"], 0)]):
                counts["focus_pairs"] += 1
                if not runs or runs[-1][-1] is not a:
                    runs.append([a])
                runs[-1].append(b)
    pack(counts, runs, staged)
    counts["draws"] = len(draws)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frames", type=Path)
    frames = parser.parse_args().frames
    output = csv.writer(sys.stdout, lineterminator="\n")
    output.writerow(["run", "scene", "frame", *FIELDS])
    with (HERE.parent / "evidence/post-frames.csv").open() as stream:
        for row in csv.DictReader(stream):
            stem = frames / row["run"] / row["scene"] / row["frame"]
            data, regs = (stem.with_suffix("." + ext).read_bytes() for ext in ("bin", "regs"))
            for key, raw in (("bin", data), ("regs", regs)):
                need(hashlib.sha256(raw).hexdigest() == row[key + "_sha256"], "unexpected " + key)
            stats = study(data, regs, int(row["frame"]))
            need(stats["draws"] == int(row["draws"]), "draw count")
            output.writerow([row["run"], row["scene"], row["frame"], *(stats[k] for k in FIELDS)])


if __name__ == "__main__":
    main()
