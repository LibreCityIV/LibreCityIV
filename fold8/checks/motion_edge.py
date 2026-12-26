"""Private PC-only control for approach direction at a raised edge."""
import argparse
import gc
import math
from pathlib import Path
import struct

import ce_jit
import motion_hit as hit
import motion_support as legs
from ce_cases import BASE, DATA, _floats as floats, _words as words


INDEX = DATA + 0x44000
BODIES = DATA + 0x48000, DATA + 0x4B000
SHAPES = DATA + 0x60000, DATA + 0x63000
UPDATE, PROBE = BASE + 0x89B4E0, BASE + 0x338A80


def scene(image):
    # The upper faces are z = 0 and z = .16, with an edge at y = .19.
    mem = legs.scene(image)
    mem.update({BASE + 0xEB9C78: words(hit.LEVEL), hit.LEVEL + 0x70: words(INDEX),
                BASE + 0xD735BC: floats(1 / 60)})
    for i, (size, center) in enumerate((((2., 2., .20), (0., 0., -.10)),
                                        ((1., .70, .26), (0., .54, .03)))):
        body, shape = BODIES[i], SHAPES[i]
        mem.update({INDEX + 8 * i: words(0x1FFF0000, body | 1),
                    body + 4: words(body + 1024, 0x400000, 0),
                    body + 16: legs.matrix(*center), body + 1036: words(shape),
                    shape: hit.level_box(image, size, shape)})
    return mem


def advance(image, template, history, forward, order):
    """Observe the two sweeps downwards. Keep the actual CE collision calls."""
    mem = {**template, legs.IK + 0x100: history}
    legs.pose(mem, forward)
    pending, queries = [], []

    def observe(cpu, pc, regs):
        if pc == PROBE:
            sp = cpu.reg_read(regs.UC_X86_REG_ESP)
            ret, start, _, radius, dest = struct.unpack("<5I", cpu.mem_read(sp, 20))
            if pending or words(radius) != floats(.10):
                raise ValueError("unexpected vertical sweep")
            pending.extend([ret, dest, struct.unpack("<f", cpu.mem_read(start + 4, 4))[0]])
        elif pending and pc == pending[0]:
            _, dest, y = pending
            count = cpu.reg_read(regs.UC_X86_REG_EAX) & 255
            if count not in (1, 2):
                raise ValueError("unexpected hit count")
            normals = {}
            for i in range(count):
                contact = dest + 96 * i
                normal, = struct.unpack("<f", cpu.mem_read(contact + 40, 4))
                normals[hit.read(cpu, contact)] = normal
            if len(normals) != count or normals.get(BODIES[0]) != 1. or not normals.keys() <= set(BODIES):
                raise ValueError("unexpected ground contact")
            queries.append((y, normals.get(BODIES[1])))
            pending.clear()

    out = [(legs.IK + 0x100, 112)] + [(legs.WORLD + 64 * j, 64) for j in (0, 2, 18, 19, 22, 23)]
    result, _, _ = hit.run(image, UPDATE, legs.IK, [0], mem, out, order=order, observe=observe)
    state, root, spine, *feet = result["out"]
    if pending or len(queries) != 2 or root != mem[legs.WORLD]:
        raise ValueError("missing probe or root change")
    points = [struct.unpack_from("<3f", foot, 48) for foot in feet]
    for ankle, toe in zip(points[::2], points[1::2]):
        if toe[1] <= ankle[1] or abs(math.dist(ankle, toe) - math.hypot(.175, .07)) > 1e-5:
            raise ValueError("foot turned backwards or changed length")
    return state, queries, struct.unpack_from("<f", spine, 56)[0], points


def check(image):
    template = scene(image)
    for order in ((0, 1), (1, 0)):
        # Two histories at the same final pose, then two nearby edges
        # with two hits each but a different slope at the edge.
        for start, end, edge, center, expected, high in ((0., .005, .190, .0875, None, False),
                                                         (.011, .005, .190, .0985, .4035, True),
                                                         (0., 0., .186, .0875, .17255, True),
                                                         (0., 0., .187, .0875, .09988, False)):
            template[BODIES[1] + 16] = legs.matrix(0., edge + .35, .03)
            history = legs.INITIAL
            for i, y in enumerate([start] + [end] * 15):
                if not i % 4:
                    gc.collect()
                history, queries, z, points = advance(image, template, history, y, order)
                for cy, normal in queries:
                    same = normal is None if expected is None else (
                        normal is not None and math.isclose(normal, expected, abs_tol=.00008))
                    if not math.isclose(cy, center, abs_tol=1e-6) or not same:
                        raise ValueError(f"edge {edge}, update {i}, unexpected contacts {queries}")
            target = 1.16 if high else 1.
            if abs(z - target) > 1e-5 or any(abs(p[1] - end) > 1e-5 for p in points[::2]):
                raise ValueError("unexpected settled position")
            if legs.reply(image, z) != int(not high) or not legs.reply(image, z, cached=True):
                raise ValueError("unexpected reply check")
            print("Body order", order, "query y mm", round(queries[0][0] * 1000, 1),
                  "edge normal z", queries[0][1],
                  "spine delta mm", round((z - 1.) * 1000), "toe z mm", round(points[1][2] * 1000))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pe", required=True, type=Path)
    check(ce_jit.read_image(parser.parse_args().pe))
