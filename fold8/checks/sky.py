"""Verify the in-frame sky replay against the actual recorded Vulkan commands."""
import argparse
import json
from pathlib import Path
import frame_diff


def need(test, message):
    if not test:
        raise ValueError(message)


def verify(path):
    events = frame_diff.read(path)
    draws = list(frame_diff.draws(events))
    frame = events[0].frame
    need(events[-1].hr == 0, "Present failed")
    commands = [json.loads(line) for line in path.with_suffix(".vk").read_text().splitlines()]
    result = []
    for row in events:
        if row.op != "probe.aba":
            continue
        i, changed, ab, pre_b, ac = row.args
        need(row.hr == 0 and ac == 0 and changed > 0, f"invalid color control at draw {i}")
        draw = draws[i-1]
        need(draw.call.op == "dev_draw_primitive" and draw.call.hr == 0, f"draw {i}")
        need(draw.states["state.depth"].args[6:9] == (1, 0, 4), "depth not restored")
        probes = [e for e in events if e.op == "probe.draw" and e.args[0] == i]
        need(len(probes) == 3, "missing draw attempts")
        test = probes[1].args[2]
        need(test in (1, 2) and [e.args[1:3] for e in probes] == [(1, 4), (2, test), (3, 4)],
             "unexpected D3D9 order")
        if test == 1:
            need(pre_b == 0 and changed == ab, "NEVER changed color")
        need(all(not e.hr and e.args[5] == 1 for e in probes), "unmarked or failed call")
        sig = draw.states["state.shader"].args[6:8]
        need(all(e.args[3:5] == sig for e in probes), "shader mismatch")
        vk = [c for c in commands if c["frame"] == frame and c["ordinal"] == i]
        need([c["depthCompare"] for c in vk] == [3, test - 1, 3], f"unexpected Vulkan comparison at {i}")
        for c in vk:
            need(c["op"] == "vkCmdDraw" and c["d3d9"] == "DrawPrimitive", "wrong command")
            need(c["depthTest"] == 1 and c["depthWrite"] == 0, "other depth state changed")
            need(c["extent"] == [2040, 1540] and c["ds"] and c["rt0"], "missing attachments")
            need(c["vkCmdBindPipeline"] and c["vkCmdBeginRendering"], "missing pipeline/pass")
            need(c["count"] == 3 * draw.call.args[-1] and c["instances"] == 1, "wrong vertex count")
        for key in ("vs", "fs", "first", "count", "ds", "rt0", "depthWrite", "depthTest"):
            need(len({c[key] for c in vk}) == 1, f"{key} changed")
        stem = path.parent / f"{frame}-{i}"
        images = [Path(f"{stem}-{label}.ppm").read_bytes() for label in ("pre", "A", "B", "C")]
        need(images[1] == images[3] and (pre_b or images[0] == images[2]) and
             (ab or images[1] == images[2]), "preview mismatch")
        result.append(dict(frame=frame, draw=i, ps=f"{sig[1]:08x}{sig[0]:08x}",
                           mode="never" if test == 1 else "less", pre_A=changed, A_B=ab,
                           pre_B=pre_b, A_C=ac, vertices=vk[0]["count"],
                           pipelines=[c["vkCmdBindPipeline"] for c in vk]))
    need(result, "no complete state comparison")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bin", type=Path)
    try:
        for record in verify(parser.parse_args().bin):
            print(json.dumps(record))
    except (OSError, ValueError, IndexError, KeyError) as exc:
        parser.error(str(exc))
