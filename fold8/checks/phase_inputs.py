"""Audit original CE particle uploads. A matching upload alone contains no phase samples."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import struct

from depth import need
import frame_diff
from visual_phase import PS_FNV, PS_SIZE

STRIDE = 108
VS = (6728, 0x8f93c18544f2aa5b)
PS = (PS_SIZE, PS_FNV)
FORMATS = {2: "<3f", 3: "<4f", 16: "<4e"}  # D3DDECLTYPE_FLOAT3, FLOAT4, FLOAT16_4


def original(draw):
    shader = draw.states.get("state.shader")
    if not shader:
        return False
    s = shader.args
    return (s[1], s[2] | s[3] << 32) == VS and (s[5], s[6] | s[7] << 32) == PS


def upload(events, draw, count):
    """Match only the just-committed NOOVERWRITE span. Zero-based, non-indexed triangles."""
    call = draw.call
    if (call.op != "dev_draw_primitive" or call.args[1:3] != (4, 0)
            or not 0 < count <= 512 or call.seq < 5):
        return False
    vb, offset, stride, freq = draw.states["state.vb0"].args[:4]
    prior = events[call.seq-4:call.seq-1]
    if (not vb or (stride, freq) != (STRIDE, 1)
            or [e.op for e in prior] != ["stage_span", "stage_lock", "stage_unlock"]
            or any(e.hr or e.tid != call.tid for e in prior)):
        return False
    span, lock, unlock = (e.args for e in prior)
    va, size = span[0], count * stride
    return (span == (va, vb, 0, offset, size, 4096)
            and lock == (va, vb, offset, size, 4096, 1, 1)
            and unlock == (va, vb, offset, size))


def unpack(words, kind):
    result = struct.unpack_from(FORMATS[kind], struct.pack("<4I", *words))
    need(all(math.isfinite(x) for x in result), "non-finite vertex data")
    return result


def decode(draw, count, packets):
    begin, *samples = packets
    need(begin.op == "phase.layout" and len(begin.args) == 10, "missing phase layout")
    ordinal, token, offset, vertices, *layout = begin.args
    vb, start = draw.states["state.vb0"].args[:2]
    need((ordinal, token, offset, vertices) == (draw.number, vb, start, count)
         and len(samples) == count, "phase upload mismatch")
    kinds = layout[1::2]
    for pos, kind in zip(layout[::2], kinds):
        need(kind in FORMATS and pos + struct.calcsize(FORMATS[kind]) <= STRIDE,
             "unsupported declaration")
    need(kinds[0] != 2, "need two UV pairs")
    rows = []
    for i, sample in enumerate(samples):
        words = sample.args
        need(sample.op == "phase.v" and len(words) == 14 and words[:2] == (ordinal, i),
             "incomplete or shuffled phase samples")
        uv, weight, position = (unpack(words[j:j+4], k) for j, k in zip((2, 6, 10), kinds))
        rows.append(dict(uv=uv, weight=weight[2], position=position[:3]))
    weights = [r["weight"] for r in rows]
    # A range alone can conflate a per-particle phase with interpolation
    # across a triangle. Do not assign particle IDs by vertex or draw order.
    triangles = [weights[i:i+3] for i in range(0, count, 3)]
    return dict(status="sampled", weight_min=min(weights), weight_max=max(weights),
                distinct_weights=len(set(weights)),
                varying_triangles=sum(min(t) != max(t) for t in triangles),
                outside=sum(not 0 <= w <= 1 for w in weights),
                different_uv=sum(r["uv"][:2] != r["uv"][2:] for r in rows), samples=rows)


def audit(events):
    need(not events[-1].hr, "failed present")
    packets = defaultdict(list)
    for event in events:
        if event.op.startswith("phase."):
            need(not event.hr and event.args, "failed phase event")
            packets[event.args[0]].append(event)
    result = []
    for draw in frame_diff.draws(events):
        if not original(draw):
            continue
        need(not draw.call.hr and not any(e.hr for e in draw.states.values()), "failed draw or state")
        count = draw.call.args[3] * 3 if draw.call.op == "dev_draw_primitive" else 0
        ok = upload(events, draw, count)
        row = dict(draw=draw.number, vertices=count, eligible=ok, status="no_samples" if ok else "unmatched")
        data = packets.pop(draw.number, [])
        if data:
            need(all(e.tid == draw.call.tid and draw.states["state.viewport"].seq < e.seq
                     < draw.states["state.shader"].seq for e in data), "misplaced phase records")
            if len(data) == 1 and data[0].op == "phase.miss":
                need(len(data[0].args) == 2 and data[0].args[1] in (1, 2, 3), "invalid miss reason")
                row.update(status="miss", detail=data[0].args[1:])
            else:
                need(ok, "phase records without matching upload")
                row.update(decode(draw, count, data))
        result.append(row)
    need(not packets, "records without a matching draw")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frame", type=Path)
    parser.add_argument("--samples", action="store_true", help="include private per-vertex values")
    args = parser.parse_args()
    try:
        rows = audit(frame_diff.read(args.frame))
        if not args.samples:
            for row in rows:
                row.pop("samples", None)
        print(json.dumps(rows, indent=2, allow_nan=False))
    except (OSError, ValueError) as error:
        parser.error(str(error))
