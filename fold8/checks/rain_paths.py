"""Trace one IV CE rain/water binding chain in archived FoldInputs v1 frames.

The IDs are local to the frame. Never infer texture contents, resource barriers,
GPU cost or a visible pixel from bindings. No access to a device or to GTA V.
"""
import argparse
import csv
from pathlib import Path
import struct
import sys

import frame_diff as fd
import visual_shaders as sm
from depth import need

INTZ = int.from_bytes(b"INTZ", "little")
# An independent source for the three names and register assignments is the
# CTAB in the caller's own pinned IV NV8 programs. Slots start at zero.
UPDATE = ((208, 0xacef2ac8a8799943), (2436, 0xe5a5acf542a9df15))
RENDER = ((4884, 0xfa82e54c01d98334), (500, 0xde0face2ebb39d0f))
WATER = (2872, 0x37f95cb279a3b59f)
SOURCES = (
    ("gpuptfx_update.fxc", "3ff71aba3fd3a0571041b8b7e3028c0a33caefd28f2d402d2f77a6a2282815e3",
     "ps", 2, UPDATE[1], {"ParticleCollisionSampler": (3, 2, 1), "gDepthViewProjMtx": (2, 68, 4)}),
    ("water.fxc", "6284c84c4a6649582860d135b73722e3e2a59a3ce1623c164b367c6e83fc95b9",
     "vs", 0, WATER, {"HeightMapSampler": (3, 0, 1), "HeightMapTransformMtx": (2, 64, 4)}),
    ("gta_rmptfx_gpurender.fxc", "57babed48c7a8f0fb87754585f69cff74fdafb1fad537034d917c093008213a7",
     "vs", 1, RENDER[0], {"PositionTexSampler": (3, 0, 1), "VelocityTexSampler": (3, 1, 1),
                          "gLightConeScale": (2, 26, 1), "gLightPointFallOff": (2, 67, 1)}),
)


def verify_programs(nv8):
    files, index = sm.index(nv8)
    for name, digest, stage, slot, signature, fields in SOURCES:
        need(files[name]["sha256"] == digest, f"unexpected {name}")
        record, = index[(stage, *signature)]
        need((record["file"], record["slot"]) == (name, slot), "wrong shader")
        pos = record["offset"]
        code = (nv8/name).read_bytes()[pos:pos+signature[0]]
        base = code.index(b"CTAB") + 4
        count, start = struct.unpack_from("<II", code, base+12)
        names = {}
        for i in range(count):
            off, kind, reg, length = struct.unpack_from("<IHHH", code, base+start+20*i)
            names[code[base+off:].split(b"\0", 1)[0].decode("ascii")] = kind, reg, length
        need(all(names.get(k) == v for k, v in fields.items()), "review CTAB slots")
    for signature, stage, name, slot in ((UPDATE[0], "vs", SOURCES[0][0], 0),
                                         (RENDER[1], "ps", SOURCES[2][0], 1)):
        record, = index[(stage, *signature)]
        need((record["file"], record["slot"]) == (name, slot), "unexpected paired shader")


def bindings(events, device, tid):
    """Snapshot the parent at SetDepthStencilSurface. The surface VA is later reused."""
    surface = {}
    level0 = {}
    generation = {}
    depth = None
    textures = {}
    for e in events:
        a = e.args
        if e.op in ("register", "retire"):
            generation[a[0]] = e.seq
            surface.pop(a[0], None)
            level0.pop(a[0], None)
            # If a texture itself is replaced, its old association is invalid.
            if e.op == "register" and a[2] == 3 and a[3:5] == (128, 128) and a[6] == INTZ and a[9]:
                surface[a[0]] = (a[1], a[9], generation.get(a[9], 0))
        elif e.op == "tex_get_surface_level":
            level0.pop(a[2], None)
            ref = surface.get(a[2])
            if not e.hr and ref and a[1] == 0 and a[0] == ref[1] and e.tid == tid:
                level0[a[2]] = ref
        elif e.op in ("dev_set_depth_stencil_surface", "dev_set_texture") and a[0] == device:
            need(e.tid == tid and not e.hr, "ambiguous binding")
            if e.op == "dev_set_depth_stencil_surface":
                ref = level0.get(a[1])
                depth = ref if ref and ref[0] == a[2] else None
            else:
                if a[1] in (2, 257):
                    textures[a[1]] = (*a[2:], generation.get(a[2], 0))
        elif e.op in fd.DRAW:
            need((a[0], e.tid) == (device, tid), "multiple contexts")
            if depth and depth[2] != generation.get(depth[1], 0):
                depth = None
            for slot, binding in tuple(textures.items()):
                if generation.get(binding[0], 0) != binding[2]:
                    del textures[slot]
            yield depth, textures.copy()


def inspect(events):
    need(events[-1].args[0] and not events[-1].hr, "empty frame or failed Present")
    first = next(e for e in events if e.op in fd.DRAW)
    writes = {}
    updates, renders, water = [], [], []
    map_draws = mrt = 0
    passes = set()
    for draw, (bound, tex) in zip(fd.draws(events), bindings(events, first.args[0], first.tid), strict=True):
        s = draw.states
        need(not draw.call.hr and "state.missing" not in s and not any(e.hr for e in s.values()),
             "unreliable draw state")
        sh, z, ps_tex = (s[k].args for k in ("state.shader", "state.depth", "state.tex"))
        vs, ps = [(sh[i+1], sh[i+2] | sh[i+3] << 32) for i in (0, 4)]
        out = [s[key].args[i:i+8] for key in ("state.rt01", "state.rt23") for i in (0, 8)]
        if all(o[0] and o[1:4] == (2040, 1540, fmt) for o, fmt in zip(out, (35, 35, 35, 111))):
            mrt += 1
            passes.add(draw.render_pass)
        if z[0] and z[1:4] == (128, 128, INTZ):
            map_draws += 1
            if bound and bound[0] == z[0] and z[6] and z[7]:
                writes[bound] = writes.get(bound, 0) + 1
        if (vs, ps) == UPDATE:
            parent, token, epoch = tex.get(2, (0, 0, 0))
            linked = [v for (_, p, g), v in writes.items()
                      if (p, g) == (parent, epoch) and token and token == ps_tex[2]]
            targets = all(o[0] and o[1:4] == (128, 128, 116) and o[6] & 15 for o in out[:2])
            updates.append((draw.number, (parent, token, epoch), linked, targets, ps_tex[:2]))
        if (vs, ps) == RENDER:
            renders.append((draw.number, sh[12:14]))
        if vs == WATER:
            # D3DVERTEXTEXTURESAMPLER0 is 257. A lingering binding in an
            # unrelated VS is not evidence that the water shader sampled it.
            water.append((draw.number, tex.get(257), sh[12]))
    status = "unresolved" if updates or renders else "no-pair"
    matched = active = same = 0
    if len(updates) == len(renders) == 1:
        u, resource, linked, targets, xy = updates[0]
        v, vt = renders[0]
        active = linked[0] if len(linked) == 1 else 0
        matched = sum(u < n and ref == resource and token == resource[1] != 0 for n, ref, token in water)
        same = int(v > u and all(xy) and xy == vt)
        if active and targets and same and matched and matched == len(water):
            status = "linked"
    return dict(frame=events[0].frame, mrt_groups=len(passes), mrt_draws=mrt,
                map_draws=map_draws, map_depth_writes_enabled=active, updates=len(updates),
                renders=len(renders), same_bindings=same, water_vs=len(water),
                water_same_map=matched, status=status)


def analyze(root, names):
    for name in names:
        folder = root/name/"trace"
        paths = sorted(folder.glob("*.bin"), key=lambda p: int(p.stem))
        need(paths and not any(folder.glob("*.part")), f"incomplete {name}")
        with (folder/"frames.csv").open(newline="") as src:
            history = list(csv.DictReader(src))
        ok = [int(x["frame"]) for x in history if x["capture"] == "ok" and x["hr"] == x["dropped"] == "0"]
        need([int(p.stem) for p in paths] == ok and all(x["capture"] in ("off", "ok") for x in history),
             "frame history mismatch")
        for path in paths:
            row = inspect(fd.read(path))
            need(row["frame"] == int(path.stem), "frame number mismatch")
            yield dict(run=name, **row)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--nv8", type=Path, required=True)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("names", nargs="+")
    args = p.parse_args()
    try:
        verify_programs(args.nv8)
        rows = list(analyze(args.root, args.names))
        out = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
        out.writeheader()
        out.writerows(rows)
    except (OSError, ValueError, KeyError, struct.error) as error:
        p.error(str(error))
