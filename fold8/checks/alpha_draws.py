"""Find possible color and cascade draws for one CE cutout shader pair in a Fold8 frame.

The same bytecode also occurs outside gta_cutout_fence. Matching the mesh and s0
can include repeated instances. AlphaRef is independent of each PS's TEXKILL.
"""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import struct

import frame_diff
import visual_shaders as shaders


PAIRS = {
    (968, "db483d2c5f46640b", 600, "7f3b36e1ecb1bbd5"): "color",
    (472, "44406c2979d58ea9", 648, "8044da768a1008a4"): "cascade",
}


def candidate(draw, candidates):
    row = shaders.draw_row(draw, candidates)
    vs, ps = row["vs"], row["ps"]
    role = PAIRS.get((vs["bytes"], vs["fnv64"], ps["bytes"], ps["fnv64"]))
    if not role or draw.call.op != "dev_draw_indexed_primitive":
        return
    states = draw.states
    decl, ib = states["state.shader"].args[8:10]
    stream = states["state.vb0"].args[:4]
    s0 = ps["textures"][0]
    if not (decl and ib and stream[0] and s0):
        return
    files = {c["file"] for c in vs["candidates"]} & {c["file"] for c in ps["candidates"]}
    if "gta_cutout_fence.fxc" not in files:
        raise ValueError("review cutout shader index")
    key = draw.call.args, decl, ib, stream, s0
    alpha = dict(zip(frame_diff.STATES["state.test"][8:11], states["state.test"].args[8:11]))
    info = dict(draw=draw.number, render_pass=draw.render_pass, alpha=alpha,
                rt=states["state.rt01"].args[1:4], s0=s0, s10=ps["textures"][10],
                vs=vs["fnv64"], ps=ps["fnv64"], possible_files=sorted(files))
    return key, role, info


def audit(frame, candidates, regs=None):
    events = frame_diff.read(frame)
    if events[-1].hr:
        raise ValueError("frame.end failed")
    draws = list(frame_diff.draws(events))
    if regs is not None:
        if regs != frame.with_suffix(".regs") or regs.stat().st_size != len(draws) * shaders.REG_BYTES:
            raise ValueError("expected matching register file")
        data = regs.read_bytes()
    meshes = defaultdict(lambda: {"color": [], "cascade": []})
    for draw in draws:
        base = (draw.number - 1) * shaders.REG_BYTES
        if regs is not None and shaders.REG_HEADER.unpack_from(data, base) != (draw.number, 0, 0):
            raise ValueError("register order or HRESULT")
        item = candidate(draw, candidates)
        if item:
            key, role, info = item
            if regs is not None:
                pos = base + shaders.REG_HEADER.size + (256 + 39) * shaders.VECTOR.size
                info["ps_c39_x"], = struct.unpack_from("<f", data, pos)
                if not math.isfinite(info["ps_c39_x"]):
                    raise ValueError("invalid PS c39.x")
            meshes[key][role].append(info)
    groups = [g for g in meshes.values() if g["color"] and g["cascade"]]
    return dict(frame=events[0].frame, color=sum(len(g["color"]) for g in groups),
                cascade=sum(len(g["cascade"]) for g in groups),
                s0_count=len({g["color"][0]["s0"] for g in groups}), groups=groups)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fxc", type=Path, required=True, help="complete CE NV8 directory")
    parser.add_argument("--frame", type=Path, required=True)
    parser.add_argument("--regs", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(audit(args.frame, shaders.index(args.fxc)[1], args.regs)))
    except (OSError, ValueError, struct.error) as error:
        parser.error(str(error))
