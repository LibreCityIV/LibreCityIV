"""Audit one Fold8 INTZ capture (.bin with adjacent .vk and .z24 files).

Print one JSON object. Depth counts compare low 24 bits, stencil counts the
upper byte. The reference for changed_to_src and equal_source_top_left is
stage 0. equal_top_left uses each stage's own first pixel. Exit 2 on invalid
input, independently of whether a depth copy appears correct.
"""
import argparse
from array import array
import json
import math
from pathlib import Path
import struct
import sys

import frame_diff

INTZ = int.from_bytes(b"INTZ", "little")
COPY = "e8de5aa0947a5e98"
BACKDROP = "9cc79ab9b9aa4e2b"
MASK = 0xffffff
LAYOUT = [(0, 0, 2, 0, 0), (0, 12, 2, 3, 0), (0, 24, 4, 10, 0), (0, 28, 1, 5, 0)]
COUNTS = {"inputs.register": 11, "inputs.element": 6, "inputs.v": 11, "inputs.stream": 4}


def need(condition, message):
    if not condition:
        raise ValueError(message)


def floats(words):
    values = struct.unpack(f"<{len(words)}f", struct.pack(f"<{len(words)}I", *words))
    need(all(math.isfinite(x) for x in values), "non-finite shader or vertex input")
    return values


def read_z(path, pixels):
    # fold8_inputs.h stores contiguous packed D24S8 words. INTZ LockRect.Pitch
    # can describe the wider GPU format and must not be used as the file stride.
    need(path.stat().st_size == 4 * pixels, f"invalid length: {path.name}")
    words = array("I")
    need(words.itemsize == 4, "expected 32-bit unsigned int")
    with path.open("rb") as stream:
        words.fromfile(stream, pixels)
    if sys.byteorder == "big":
        words.byteswap()
    return words


def stats(words, source):
    need(len(words) == len(source) > 0, "depth size mismatch")
    # Bound memory even for a frame with millions of distinct low-24 values.
    seen = bytearray(1 << 24)
    stencil = [0] * 256
    low, high, top, src_top = MASK, 0, words[0] & MASK, source[0] & MASK
    equal = equal_src = changed = larger = stencil_changed = 0
    for value, original in zip(words, source):
        z = value & MASK
        if z < low:
            low = z
        if z > high:
            high = z
        seen[z] = 1
        stencil[value >> 24] += 1
        equal += z == top
        equal_src += z == src_top
        delta = z - (original & MASK)
        changed += delta != 0
        larger += abs(delta) > 1
        stencil_changed += (value ^ original) > MASK
    return dict(min=low, max=high, unique=seen.count(1), top_left=top,
                equal_top_left=equal, equal_source_top_left=equal_src,
                changed_to_src=changed, changed_over_one=larger,
                stencil={str(i): n for i, n in enumerate(stencil) if n},
                stencil_changed_to_src=stencil_changed)


def unit_quad(vertices):
    a, b = set(vertices[:3]), set(vertices[3:])
    corners = {(0, 0, 0), (0, 1, 0), (1, 0, 0), (1, 1, 0)}
    if len(a) != 3 or len(b) != 3 or a | b != corners:
        return False
    p, q = a & b
    return p[0] != q[0] and p[1] != q[1]


def inputs(events, draw, first_z, previous):
    width, height = first_z.args[3:5]
    grouped = {op: [] for op in COUNTS}
    for row in events:
        if row.op not in COUNTS:
            continue
        need(row.args and len(row.args) == COUNTS[row.op], f"invalid {row.op}")
        if row.args[0] != draw.number:
            continue
        need(row.tid == draw.call.tid and previous < row.seq < first_z.seq and not row.hr,
             f"failed or misplaced {row.op} at draw {draw.number}")
        grouped[row.op].append(row.args[1:])
    regs = grouped["inputs.register"]
    need([r[:2] for r in regs] == [(0, i) for i in range(16)] + [(1, 66)],
         f"missing or duplicate registers at draw {draw.number}")
    c66 = floats(regs[-1][2:6])
    cached = floats(regs[-1][6:])
    streams = grouped["inputs.stream"]
    vb = draw.states["state.vb0"].args
    need(streams == [vb[:3]] and vb[0] and vb[2] == 36, f"vertex stream mismatch at draw {draw.number}")
    need(grouped["inputs.element"] == LAYOUT, f"vertex layout mismatch at draw {draw.number}")
    vertices = grouped["inputs.v"]
    need([v[0] for v in vertices] == list(range(6)), f"missing or duplicate vertices at draw {draw.number}")
    positions = [floats(v[1:4]) for v in vertices]
    uv = [floats(v[8:10]) for v in vertices]
    result = dict(c66=c66, cached_c66=cached, c66_matches_cache=regs[-1][2:6] == regs[-1][6:],
                  vs_cache_mismatches=[r[1] for r in regs[:-1] if r[2:6] != r[6:]],
                  stream=dict(id=vb[0], offset=vb[1], stride=vb[2], xyz=positions, uv=uv))
    if first_z.args[1] == 0:
        scaled = (c66[2] * width, c66[3] * height)
        result.update(c66_scaled=scaled, c66_pixel_step=all(abs(v - 1) <= 1e-6 for v in scaled),
                      unit_quad=unit_quad(positions), uv_matches_xy=uv == [v[:2] for v in positions])
    return result


def inspect_draw(events, draws, commands, z, source=None):
    n, _, surface, w, h, _, _ = z.args
    draw = draws[n - 1]
    expected_ps = COPY if source else BACKDROP
    call = draw.call
    need(call.op == "dev_draw_primitive" and not call.hr and call.args[1:] == (4, 0, 2),
         f"invalid DrawPrimitive at {n}")
    need("state.missing" not in draw.states and not any(r.hr for r in draw.states.values()),
         f"invalid draw state at {n}")
    state = {k: v.args for k, v in draw.states.items()}
    shader, depth, rt = state["state.shader"], state["state.depth"], state["state.rt01"]
    ps = f"{shader[7]:08x}{shader[6]:08x}"
    need(ps == expected_ps and shader[4] and shader[5], f"unexpected pixel shader at draw {n}")
    need(depth[:5] == (surface, w, h, INTZ, 0), f"INTZ surface mismatch at draw {n}")
    need(rt[0] and rt[1:5] == (w, h, 113, 0), f"invalid RT0 at draw {n}")
    texture = state["state.tex"][0]
    need(expected_ps != COPY or texture, "missing copy sampler s0")
    matches = [c for c in commands if c["frame"] == call.frame and c["ordinal"] == n]
    # Optional controls repeat the original ordinal after stage 1. Its first
    # vkCmdDraw is the game draw. Do not mix in the later test shaders.
    repeats = sum(row.op == "inputs.repeat" and not row.hr and row.args[:1] == (n,)
                  for row in events) if expected_ps == COPY else 0
    need(len(matches) == 1 + repeats, f"unexpected Vulkan command count at draw {n}")
    vk = matches[0]
    need(vk["op"] == "vkCmdDraw" and vk["d3d9"] == "DrawPrimitive"
         and vk["first"] == 0 and vk["count"] == 6 and vk["instances"] == 1
         and vk["extent"] == [w, h] and vk["rt0"] and vk["ds"]
         and vk["vkCmdBindPipeline"] and vk["vkCmdBeginRendering"], f"invalid Vulkan draw {n}")
    need((vk["depthTest"], vk["depthWrite"], vk["depthCompare"]) ==
         (depth[6], depth[7], depth[8] - 1), f"D3D9/Vulkan depth mismatch at draw {n}")
    # The wrapper records inputs before its first readback and only logs the
    # draw after submitting it.
    previous = draws[n - 2].call.seq if n > 1 else 0
    return dict(draw=n, ps=ps, depth_state=depth[6:9], s0_texture=texture,
                vk={key: vk[key] for key in ("ds", "rt0", "vkCmdBindPipeline", "depthTest",
                                             "depthWrite", "depthCompare")},
                **inputs(events, draw, source or z, previous))


def verify(path):
    events = frame_diff.read(path)
    draws = list(frame_diff.draws(events))
    frame = events[0].frame
    need(not events[-1].hr, "Present failed")
    stages = []
    for row in events:
        if row.op != "inputs.z":
            continue
        need(len(row.args) >= 2, "short inputs.z")
        if row.args[1] >= 3:
            continue
        need(len(row.args) == 7 and not row.hr, f"invalid inputs.z at seq={row.seq}")
        n, stage, surface, w, h, fmt, pitch = row.args
        need(stage == len(stages), "duplicate or out-of-order depth stage")
        need(0 < n <= len(draws) and surface and fmt == INTZ and 0 < w <= 16384
             and 0 < h <= 16384 and pitch in (w * 4, w * 8), f"invalid INTZ stage {stage}")
        call = draws[n - 1].call
        need(row.tid == call.tid and row.seq < call.seq and
             (n == 1 or draws[n - 2].call.seq < row.seq), f"misplaced inputs.z stage {stage}")
        stages.append(row)
    need(len(stages) == 3, "expected inputs.z stages 0, 1 and 2")
    source, copied, backdrop = stages
    need(source.args[0] == copied.args[0] < backdrop.args[0], "invalid depth draw order")
    w, h = source.args[3:5]
    need(all(r.args[3:5] == (w, h) for r in stages), "inconsistent dimensions")
    commands = [json.loads(line) for line in path.with_suffix(".vk").read_text().splitlines()]
    copy = inspect_draw(events, draws, commands, copied, source)
    sky = inspect_draw(events, draws, commands, backdrop)
    reports, samples = [], []
    for row in stages:
        n, stage, surface, _, _, _, pitch = row.args
        words = read_z(path.parent / f"{frame}-{n}-{stage}.z24", w * h)
        samples.append(words)
        reports.append(dict(stage=stage, draw=n, surface=surface, pitch=pitch,
                            **stats(words, samples[0])))
    changed = stencil_changed = 0
    for a, b in zip(samples[1], samples[2]):
        changed += bool((a ^ b) & MASK)
        stencil_changed += (a ^ b) > MASK
    comparison = dict(same_surface=copied.args[2] == backdrop.args[2],
                      same_vk_ds=copy["vk"]["ds"] == sky["vk"]["ds"],
                      changed_from_copy=changed, stencil_changed_from_copy=stencil_changed)
    return dict(frame=frame, width=w, height=h, packed_row_bytes=w * 4,
                copy=copy, backdrop=sky, stages=reports, before_sky=comparison)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bin", type=Path)
    try:
        print(json.dumps(verify(parser.parse_args().bin), allow_nan=False))
    except (OSError, EOFError, ValueError, TypeError, KeyError, IndexError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
