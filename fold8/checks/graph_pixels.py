"""Audit the two specific SM3 paths in the private Frames reference archive.

Requires .bin, .regs and .post. Depth arithmetic follows fold-depth.md for
the pinned shader only. It assumes correct vPos and mip 0 with point sampling.
It does not prove the driver, LOD choice, stencil, barriers or output equality.
A single local read cannot replace the seven tone inputs. See fold-post.md.
"""
import argparse
import csv
from pathlib import Path
import struct
import sys

from depth import need
import frame_diff as fd
import render_graph as rg


# (length, FNV64) of the actual VS and PS, not the run-relative ordinal.
DEPTH = ((168, 0x241764654d2dd80f), (340, 0xe8de5aa0947a5e98))
TONE = ((228, 0x7d19d4d80bb1056e), (3800, 0x05080a0dc2bf80b3))
SCREEN = (2040, 1540)


def f32(n):
    return struct.unpack("<f", struct.pack("<f", n))[0]


def margin(size, scale):
    """Minimum distance to either boundary in texels. Negative means outside."""
    # The PS uses vPos, not the interpolation of a UV varying. DXVK SM3
    # subtracts 0.5 from the pixel center, so the input is exactly i.
    result = 1.0
    for i in range(size):
        u = f32(f32(i+f32(.51))*scale)
        x = u*size-i
        if not 0 <= x < 1:
            return -1
        result = min(result, x, 1-x)
    return result


def check_planes(path, mrt, tone):
    with path.open() as stream:
        planes = {r[1]: r for r in csv.reader(stream)}
    for index in range(4):
        row = planes[f"mrt{index}"]
        rt = mrt.states[("state.rt01", "state.rt23")[index//2]].args
        need(int(row[0]) == mrt.number and int(row[2], 16) == rt[index%2*8]
             and int(row[-1], 16) == 0, "MRT identity mismatch")
    sources = [planes[f"tone{i}"] for i in range(7)]
    need(all(int(r[0]) == tone.number and not int(r[-1], 16) for r in sources),
         "tone inputs not tied to the same draw")
    need(sources[0][2] == planes["mrt2"][2] and sources[6][2] == planes["mrt3"][2],
         "missing G-buffer history")
    return [tuple(map(int, row[3:5])) for row in sources]


def inspect(root, item, events, shaders):
    base = root/item["run"]/item["scene"]/item["frame"]
    regs = rg.read_regs(base.with_suffix(".regs"), events[-1].args[0], item["regs_sha256"])
    draws = list(fd.draws(events))
    depth = [d for d in draws if rg.signatures(d) == DEPTH]
    tone, = (d for d in draws if rg.signatures(d) == TONE)
    need(len(depth) == 2 and depth[0].number < tone.number == int(item["tone_draw"]) < depth[1].number,
         "unexpected pass order")
    mrt = draws[depth[0].number-2]
    targets, source = rg.passes.attachments(mrt)
    need(tuple(t[3] for t in targets) == (35, 35, 35, 111) and
         source[1:5] == (*SCREEN, rg.passes.INTZ, 0), "unexpected depth source")
    dims = check_planes(base.with_suffix(".post"), mrt, tone)
    counts = {}
    for pair in (TONE, DEPTH):
        size, key = pair[1]
        counts[pair] = shaders("ps", (size, key & 0xffffffff, key >> 32))
    need(counts[DEPTH] == {0: (1, True)}, "depth operation changed")
    need(sorted(counts[TONE]) == list(range(7)), "tone sampler set changed")
    state, start, margins = {}, 0, []
    for draw in depth:
        for e in events[start:draw.call.seq-1]:
            if e.op == "dev_set_sampler_state" and e.args[1] == 0:
                need(not e.hr and (e.tid, e.args[0]) == (draw.call.tid, draw.call.args[0]),
                     "unreliable sampler state")
                state[e.args[2]] = e.args[3]
        start = draw.call.seq
        need([state.get(i) for i in (1, 2, 5, 6, 7)] == [3, 3, 1, 1, 1],
             "expected U/V clamp and point MAG/MIN/MIP")
        z, vp = (draw.states[k].args for k in ("state.depth", "state.viewport"))
        rect = (0, 0, *SCREEN)
        need(z[0] != source[0] and z[1:5] == source[1:5] and z[6:9] == (1, 1, 8)
             and not draw.states["state.rt01"].args[6] & 15 and
             vp[:4] == rect and (not vp[6] or vp[7:11] == rect), "depth copy state changed")
        offset = (draw.number-1)*rg.REG_SIZE
        scale = struct.unpack_from("<2f", regs, offset+12+16*(256+66)+8)
        margins.extend(margin(n, scale[i]) for i, n in enumerate(SCREEN))
    graph = rg.analyze(events, shaders)
    runs = rg.passes.analyze(events)
    node = {n: r["pass"] for r in runs for n in range(r["first"], r["first"]+r["draws"])}
    src, dst, last = (node[d.number] for d in (mrt, *depth))
    z_out, = (w for w in graph["outputs"] if w["producer"] == src and w["slot"] == "z")
    need(z_out["last_sampler"] == last and all(
        any(e["user"] == run and e["stage"] == "ps" and e["sampler"] == 0
            for e in z_out["edges"]) for run in (dst, last)), "missing depth dependencies")
    need(runs[node[tone.number]-1]["draws"] == 1, "tone pass not isolated")
    return dict(run=item["run"], scene=item["scene"], frame=item["frame"], mrt=src,
                first_depth=dst, last_depth=last, point_lod0_margin=round(min(margins), 6),
                tone_pass=node[tone.number], tone_draw=tone.number,
                tone_other_extent=sum(pair != SCREEN for pair in dims),
                tone_hdr_tex=counts[TONE][2][0], tone_stencil_copy_tex=counts[TONE][6][0])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nv8", type=Path, required=True)
    parser.add_argument("frames", type=Path)
    args = parser.parse_args()
    try:
        index = rg.Shaders(args.nv8)
        rows = [inspect(args.frames, item, ev, index)
                for item, ev in rg.passes.reference_frames(args.frames)]
    except (ValueError, KeyError, OSError, IndexError, struct.error) as error:
        parser.error(str(error))
    writer = csv.DictWriter(sys.stdout, rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
