"""Map one Fold8 v1 frame to consecutive attachment runs, without GPU time estimates."""
import argparse
import csv
import hashlib
from itertools import groupby
from pathlib import Path
import sys

import frame_diff as fd


EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"
INTZ = int.from_bytes(b"INTZ", "little")
FIELDS = ("run scene frame pass phase first draws width height rt_formats ds_format "
          "indexed triangles shader_pairs z_writes blend full_view_2tri color_2tri_no_z_blend").split()


def attachments(draw):
    states = draw.states
    if draw.call.hr or "state.missing" in states or any(e.hr for e in states.values()):
        raise ValueError(f"unreliable state at draw {draw.number}")
    rt = tuple(states[k].args[i:i+6] for k in ("state.rt01", "state.rt23") for i in (0, 8))
    if not all(rt[0][:4]):
        raise ValueError(f"missing RT0 at draw {draw.number}")
    return rt, states["state.depth"].args[:6]


def runs(events):
    # A full Z clear can start a new pass even when surfaces are reused.
    previous = start = 0
    device = None
    for draw in fd.draws(events):
        context = draw.call.tid, draw.call.args[0]
        if device and context != device:
            raise ValueError("multiple draw threads or devices")
        device = context
        cleared = False
        for op in events[previous:draw.call.seq-1]:
            if op.op in ("dev_clear", "dev_set_render_target", "dev_set_depth_stencil_surface"):
                if op.args[0] != device[1]:
                    continue
                if op.tid != device[0] or op.hr:
                    raise ValueError("ambiguous attachment transition")
                if op.op == "dev_clear":
                    cleared |= not op.args[1] and bool(op.args[3] & 2)
                else:
                    cleared = False
        previous = draw.call.seq
        if cleared:
            start = previous
        yield (attachments(draw), start), cleared, draw


def summarize(group, width, height):
    shaders = set()
    indexed = triangles = writes = blend = pairs = color = 0
    for d in group:
        op, args = d.call.op, d.call.args
        indexed += "indexed" in op
        if args[1] in (4, 5, 6):  # triangle list, strip or fan
            triangles += args[fd.FIELDS[op].index("prim_count")]
        s = d.states
        sh, z, vp = (s[k].args for k in ("state.shader", "state.depth", "state.viewport"))
        shaders.add((sh[1:4], sh[5:8]))
        writes += bool(z[0] and z[6] and z[7])
        blend += bool(vp[11])
        # A full viewport is a necessary clue, not proof of pixel coverage.
        rect = (0, 0, width, height)
        if (op == "dev_draw_primitive" and args[1] in (4, 5, 6) and args[3] == 2
                and vp[:4] == rect and (not vp[6] or vp[7:11] == rect)):
            pairs += 1
            color += bool(s["state.rt01"].args[6] & 15 and not z[6] and not vp[11])
    return dict(indexed=indexed, triangles=triangles, shader_pairs=len(shaders),
                z_writes=writes, blend=blend, full_view_2tri=pairs, color_2tri_no_z_blend=color)


def analyze(events):
    if events[-1].hr or not events[-1].args[0]:
        raise ValueError("failed Present or empty frame")
    rows, candidates = [], []
    for ((rt, ds), _), items in groupby(runs(events), key=lambda x: x[0]):
        _, cleared, first = next(items)
        group = [first, *(d for _, _, d in items)]
        width, height = rt[0][1:3]
        formats = "+".join(str(t[3]) if t[0] else "-" for t in rt).rstrip("+-")
        stats = summarize(group, width, height)
        # The reference frames use 1024, while IV on High uses 2048.
        if (width == height and width in (1024, 2048) and rt[0][3:5] == (114, 0)
                and not any(t[0] for t in rt[1:])
                and ds[0] and ds[1:5] == (width, height, INTZ, 0)):
            candidates.append((len(rows), cleared and stats["z_writes"] > 0))
        rows.append({"frame": first.call.frame, "pass": len(rows)+1, "first": first.number,
                     "draws": len(group), "width": width, "height": height,
                     "rt_formats": formats, "ds_format": ds[3] if ds[0] else 0, **stats})
    ids = [index for index, ok in candidates if ok]
    sizes = {rows[index]["width"] for index in ids}
    for i, row in enumerate(rows):
        if len(candidates) != 4 or len(ids) != 4 or len(sizes) != 1:
            row["phase"] = "ambiguous" if candidates else "no_cascades"
        elif i in ids:
            row["phase"] = f"c{ids.index(i)+1}"
        else:
            row["phase"] = "before" if i < ids[0] else "after" if i > ids[-1] else "between"
    return rows


def reference_frames(root):
    with (EVIDENCE / "post-frames.csv").open() as stream:
        for r in csv.DictReader(stream):
            path = root / r["run"] / r["scene"] / (r["frame"] + ".bin")
            if hashlib.sha256(path.read_bytes()).hexdigest() != r["bin_sha256"]:
                raise ValueError("reference hash mismatch")
            events = fd.read(path)
            if events[0].frame != int(r["frame"]) or events[-1].args[0] != int(r["draws"]):
                raise ValueError("reference frame mismatch")
            yield r, events


def reference(root):
    for r, events in reference_frames(root):
        for row in analyze(events):
            yield dict(run=r["run"], scene=r["scene"], **row)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="one .bin file or the Frames reference directory")
    source = parser.parse_args().source
    try:
        rows = list(reference(source)) if source.is_dir() else analyze(fd.read(source))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    writer = csv.DictWriter(sys.stdout, FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
