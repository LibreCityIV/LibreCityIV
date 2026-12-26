"""Check one manually identified triangle over three original-PS frames.

    phase_sequence.py RUN --confirmed 101:25:0 102:26:2 103:25:2

Each triple is frame:draw:triangle (draw starts at 1, triangle at 0).
First inspect phase_inputs.py --samples and confirm the same particle,
triangle and atlas in one capture. Matching slots cannot prove identity.
Exit 0 for consistent direction, 1 for opposite or inconclusive, 2 on
invalid inputs. This cannot establish visual quality or interpolation speed.
"""
import argparse
import json
from pathlib import Path

from depth import need
import frame_diff
import phase_inputs


def triangle(samples, half=False):
    """Conservative flipbook case: one translated UV triangle, one scalar phase."""
    need(len(samples) == 3, "missing triangle")
    w = samples[0]["weight"]
    need(0 <= w <= 1 and all(v["weight"] == w for v in samples),
         "weight outside [0,1] or varies across triangle")
    uv = [v["uv"] for v in samples]
    need(all(0 <= x <= 1 for v in uv for x in v), "UV outside atlas")
    # Two differences of rounded UVs need not agree exactly, even for
    # translated cells of a 7x7 atlas. Allow two ULPs just below 1.0.
    eps = 2 ** (-10 if half else -23)
    offsets = [(z-x, t-y) for x, y, z, t in uv]
    need(all(max(v)-min(v) <= eps for v in zip(*offsets))
         and all(max(abs(x), abs(y)) > eps for x, y in offsets), "need distinct translated UVs")
    (x, y), (a, b), (c, d) = [v[:2] for v in uv]
    need((a-x)*(d-y) != (b-y)*(c-x), "degenerate UV triangle")
    return tuple(sorted(v[:2] for v in uv)), tuple(sorted(v[2:] for v in uv)), w


def direction(track):
    # VS2 copies v3 to TEXCOORD0. blend PS2 reads xy into r1, zw into r2,
    # then lrp r3, r4.x, r2, r1. Thus w=1 selects zw, w=0 selects xy.
    # https://learn.microsoft.com/en-us/windows/win32/direct3dhlsl/lrp---ps
    cells = [p[:2] for p in track]
    weights = [p[2] for p in track]
    edges = [i for i in (0, 1) if cells[i] != cells[i+1]]
    out = dict(status="inconclusive", weights=weights)
    if len(edges) != 1:
        return dict(out, reason="need one switch and one unchanged pair")
    i, = edges
    old, new = cells[i:i+2]
    forward, backward = old[1] == new[0], old[0] == new[1]
    if forward == backward:
        return dict(out, reason="need one shared cell changing channels")
    progress = weights if forward else [1-w for w in weights]
    before, after = progress[i], 1-progress[i+1]
    inside = progress[2-i] - progress[1-i]
    # Require the shared cell to dominate both sides of the boundary, and
    # a strictly advancing in-pair weight. Opposite requires both contrary signs.
    if before > .5 and after > .5 and inside > 0:
        out["status"] = "consistent"
    elif before < .5 and after < .5 and inside < 0:
        out["status"] = "opposite"
    else:
        out["reason"] = "ambiguous boundary or in-pair direction"
    return dict(out, switch_after_sample=i+1, shared="zw->xy" if forward else "xy->zw",
                shared_weights=[before, after], within_step=inside)


def check(run, selectors):
    need(len(selectors) == 3, "need three selectors")
    first = selectors[0][0]
    track, previous_end, identity = [], 0, None
    for i, (frame, ordinal, index) in enumerate(selectors):
        need(frame == first+i and min(frame, ordinal) > 0 and index >= 0,
             "expected consecutive frames and valid indices")
        path = run / f"{frame}.bin"
        need(path.is_file() and not path.is_symlink(), "need a local frame in this capture")
        events = frame_diff.read(path)
        need(events[0].frame == frame and previous_end < events[0].ns <= events[-1].ns,
             "frame number or time mismatch")
        previous_end = events[-1].ns
        rows = phase_inputs.audit(events)
        row = next((r for r in rows if r["draw"] == ordinal), None)
        need(row and row["status"] == "sampled", "need original pair with phase samples")
        draw = next(d for d in frame_diff.draws(events) if d.number == ordinal)
        atlas = draw.states["state.tex"].args[0]
        layout = next(e.args[4:] for e in events if e.op == "phase.layout" and e.args[0] == ordinal)
        key = draw.call.args[0], atlas, layout
        need(atlas and (i == 0 or identity == key), "missing or changed atlas, device or layout")
        identity = key
        need(not any(e.op in ("register", "retire") and e.args[1] == atlas
                     and (i > 0 or e.seq > draw.call.seq) and (i < 2 or e.seq < draw.call.seq)
                     for e in events), "atlas lifetime changed")
        track.append(triangle(row["samples"][3*index:3*index+3], half=layout[1] == 16))
    return dict(direction(track), selectors=selectors)


def selector(text):
    fields = text.split(":")
    if len(fields) != 3 or not all(v.isdecimal() for v in fields):
        raise argparse.ArgumentTypeError("expected frame:draw:triangle")
    return tuple(map(int, fields))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run", type=Path)
    parser.add_argument("--confirmed", required=True, nargs=3, type=selector, metavar="F:D:T")
    args = parser.parse_args()
    try:
        result = check(args.run, args.confirmed)
        print(json.dumps(result, allow_nan=False))
        raise SystemExit(0 if result["status"] == "consistent" else 1)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
