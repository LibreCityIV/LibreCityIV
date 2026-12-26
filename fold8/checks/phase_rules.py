"""Match archived draw_soft constants to IV core rules. Optional exhaust-only trial.

Only the original, hash-pinned type 36 WPFL is edited. Layout references:
openRAGE c16dccb, world/wpfl.rs, and ptfxwiz 7bbb505, rmptfx/PtxRule.h.
A matching rule is a candidate, not a live particle or a bound texture ID.
"""
import argparse
from collections import Counter, defaultdict
import csv
import json
import math
from pathlib import Path
import struct
import zipfile
import zlib

from depth import need
import frame_diff
import phase_inputs
from visual_archive import REFERENCE, inputs
from visual_assets import checked_path, digest, export, rollback_test
import visual_phase
import visual_shaders as sm

ASSET = Path("pc/data/effects/gta_core.wpfl")
SOURCE = "2e236c64e8a570254c12d013d970935217ec54f55382d5db9a9d1536fcdab3a6"
VIRTUAL, PHYSICAL = 0x6a2000, 0x308000
TARGET = "veh_exhaust_car_smoke"
VS = ("BiasToCamera", "WrapScale", "WrapBias", "Diffuse", "ExtraLights", "AmbientAmount",
      "SuperAlpha", "NormalArc", "gScaleFade", "UseShadows", "AmbientShadows", "LightIntensityClamp")
FIELDS = (*VS, "gSoftness")
OLDER = {
    "entity": (725459, 0x15e000, "03579e022dce1919ce531aaa2700cf7a9742909db1fac2b380601d570270b605"),
    "script": (637841, 0x46000, "d667eb84857d7260445c841f060e2d4e263ea683cfe14eba6093e8e3365eca0d"),
}


def load(ce):
    with checked_path(ce, ASSET).open("rb") as f:
        source = f.read(2231774 + 1)
    need(digest(source) == SOURCE, "expected original IV core WPFL")
    body = zlib.decompress(source[12:])
    need(len(body) == VIRTUAL+PHYSICAL, "unexpected WPFL size")
    return source, body


def rules(body, older_limit=None, *, techniques=("draw_soft",), locations=False):
    """For the two type 27 inputs, restrict comparison to shared static fields."""
    limit = older_limit or VIRTUAL
    need(len(body) >= limit, "truncated WPFL virtual block")

    def read(pos, fmt="I"):
        need(0 <= pos <= limit-struct.calcsize("<"+fmt), "outside virtual block")
        return struct.unpack_from("<"+fmt, body, pos)

    def pointer(pos):
        raw, = read(pos)
        need(0x50000000 <= raw < 0x50000000+limit, "invalid virtual pointer")
        return raw - 0x50000000

    def string(pos):
        start = pointer(pos)
        end = body.find(b"\0", start, min(start+256, limit))
        need(end > start, "invalid name")
        return body[start:end].decode("ascii")

    def items(pos):
        _, n, cap = read(pos, "IHH")
        need(n <= cap <= 4096, "invalid array length")
        if not n:
            return []
        start = pointer(pos)
        return [pointer(start+4*i) for i in range(n)]

    effects = defaultdict(list)
    for effect in ([] if older_limit else items(pointer(0x18)+0x18)):
        for event in items(effect+0x130):
            # Other event types can have different data at +0x4c.
            addr, = read(event+0x4c)
            effects[addr-0x50000000].append(effect)
    candidates = []
    kind_offset, shader_offset = (0x124, 0x5f0) if older_limit else (0x128, 0x678)
    for r in items(pointer(0xc)+0x18):
        if body[r+kind_offset:r+kind_offset+9] != b"ptxsprite":
            continue
        shader = r+shader_offset
        if string(shader+4) != "gta_rmptfx_litsprite" or string(shader+8) not in techniques:
            continue
        params, textures = {}, []
        for v in items(shader+0x14):
            kind, = read(v+0x10)
            if not older_limit and kind >> 24 == 6:
                textures.append(string(v+0x24))
            if kind == 0x2020000:
                field = string(v+8)
                need(field not in params, "duplicate parameter")
                params[field] = v+0x20
        if older_limit:
            common = {k: read(params[k], "f")[0] for k in FIELDS if k in params}
            need(len(common) == 8 and all(map(math.isfinite, common.values())), "review type 27")
            candidates.append(common)
            continue
        need(set(params) == set(FIELDS) and len(textures) == 1, "review sprite fields")
        values = tuple(read(params[k], "f")[0] for k in FIELDS)
        need(all(map(math.isfinite, values)), "invalid rule values")
        props = [r+0x198+j*0x34 for j in range(24)]
        rate, = [p for p in props if read(p+0x28) == (0x10,)]
        n, = read(rate+0x1c, "H")
        need(1 <= n <= 256, "invalid key count")
        base = pointer(rate+0x18)
        rates = [read(base+0x30*i+0x10, "ff") for i in range(n)]
        candidates.append(dict(name=string(r+0x124), texture=textures[0], blend=read(r+0x104)[0],
                               effects=sorted({string(x+0xf8) for x in effects[r]}),
                               frames=read(r+0x170, "5I"), rates=rates, values=values,
                               softness_offset=params["gSoftness"]))
        if locations:
            candidates[-1].update(offset=r, technique=string(shader+8),
                                  technique_offset=pointer(shader+8))
    return candidates


def cross_check(ce, selected):
    """Absence of the other five keys is not counted as contradictory evidence."""
    report = {}
    for group, (size, limit, sha) in OLDER.items():
        with checked_path(ce, ASSET.with_name("gta_"+group+".wpfl")).open("rb") as f:
            source = f.read(size+1)
        need(digest(source) == sha, "unexpected type 27 WPFL")
        others = rules(zlib.decompress(source[12:]), limit)
        counts = {}
        for c in selected:
            expected = dict(zip(FIELDS, c["values"]))
            counts[c["name"]] = min(sum(abs(x-expected[k]) > 1e-5 for k,x in row.items())
                                    for row in others)
        report[group] = dict(draw_soft=len(others), min_different_of_8=counts)
    return report


def registers(ce):
    data = checked_path(ce, visual_phase.ASSET).read_bytes()
    need(digest(data) == visual_phase.FXC_SHA256, "expected original NV8 litsprite")
    need(data.count(b"\x0adraw_soft\0\x01\x02\x02\x00") == 1, "review technique slots")
    result = []
    for (stage, size, fnv), pos, slot in sm.fragments(data):
        if slot != 2:
            continue
        need((size, fnv) == (phase_inputs.VS if stage == "vs" else phase_inputs.PS), "wrong shader")
        code = data[pos:pos+size]
        table = code.index(b"CTAB") + 4
        count, start = struct.unpack_from("<II", code, table+12)
        names = {}
        for i in range(count):
            off, kind, reg, length = struct.unpack_from("<IHHH", code, table+start+i*20)
            if kind == 2 and length == 1:
                names[code[table+off:].split(b"\0", 1)[0].decode("ascii")] = reg
        if stage == "vs":
            # WPFL variable names omit the g prefix except gScaleFade.
            for field in VS:
                name = {"AmbientShadows": "gAmbientShadow", "gScaleFade": field}.get(field, "g"+field)
                result.append(names[name])
        else:
            result.append(256+names["gSoftness"])
    need(result == [*range(64, 76), 256+66], "review CTAB assignment")
    return result


def match(values, candidates):
    need(len(values) == len(FIELDS) and all(map(math.isfinite, values)), "invalid draw vector")
    return [c for c in candidates if c["values"] == values]


def identify(regs, number, slots, candidates):
    offset = (number-1)*sm.REG_BYTES
    need(number > 0 and offset+sm.REG_BYTES <= len(regs)
         and sm.REG_HEADER.unpack_from(regs, offset) == (number, 0, 0), "invalid registers")
    base = offset + sm.REG_HEADER.size
    values = tuple(sm.VECTOR.unpack_from(regs, base+i*16)[0] for i in slots)
    flag = sm.VECTOR.unpack_from(regs, base+(256+72)*16)[0]
    return dict(draw=number, gSoftness=values[-1], hybrid=flag,
                candidates=[c["name"] for c in match(values, candidates)])


def archive(frames, slots, candidates):
    for row in csv.DictReader(REFERENCE.read_text().splitlines()):
        with inputs(frames, row) as path:
            commands = path.with_suffix(".bin")
            regs = path.with_suffix(".regs").read_bytes()
            need(digest(commands.read_bytes()) == row["bin_sha256"]
                 and digest(regs) == row["regs_sha256"], "unexpected reference frame")
            for draw in frame_diff.draws(frame_diff.read(commands)):
                if not phase_inputs.original(draw):
                    continue
                yield dict(run=row["run"], frame=int(row["frame"]),
                           **identify(regs, draw.number, slots, candidates))


def change(body, field):
    need(0x20 <= field <= len(body)-4 and struct.unpack_from("<f", body, field) == (4.0,),
         "unexpected exhaust softness")
    # Reject shared variables, even when only one matching rule uses the texture.
    need(body.count(struct.pack("<I", 0x50000000+field-0x20)) == 1, "shared softness variable")
    return body[:field] + struct.pack("<f", 1.0) + body[field+4:]


def rehearse(ce, out=None):
    original, body = load(ce)
    before = rules(body)
    target, = [c for c in before if c["name"] == TARGET]
    need(target["effects"] == ["veh_exhaust_car"] and target["texture"] == "cig_smoke_sheet",
         "review exhaust references")
    field = target["softness_offset"]
    revised = change(body, field)
    result = original[:12]+zlib.compress(revised, 9)
    again = zlib.decompress(result[12:])
    need(again == revised, "WPFL recompression mismatch")
    target["values"] = (*target["values"][:-1], 1.0)
    need(rules(again) == before, "unexpected rule changes")
    rollback_test(ASSET, original, result)
    report = dict(path=str(ASSET), source_sha256=SOURCE, sha256=digest(result), bytes=len(result),
                  rule=TARGET, field="gSoftness", offset=field, old=4, new=1)
    if out is not None:
        export(out, {"ce": ce}, ASSET, result, report)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ce", type=Path, required=True)
    p.add_argument("--frames", type=Path)
    p.add_argument("--others", action="store_true", help="compare selected candidates to type 27 (needs --frames)")
    p.add_argument("--out", type=Path, help="optional new temporary folder for the isolated exhaust trial")
    args = p.parse_args()
    if args.others and not args.frames:
        p.error("--others requires --frames")
    try:
        candidates = rules(load(args.ce)[1])
        slots = registers(args.ce)
        result = dict(draw_soft=len(candidates), blends=dict(Counter(c["blend"] for c in candidates)),
                      zero_rate=sum(not any(x or y for x,y in c["rates"]) for c in candidates))
        if args.frames:
            draws = list(archive(args.frames, slots, candidates))
            names = {name for d in draws for name in d["candidates"]}
            selected = [c for c in candidates if c["name"] in names]
            result.update(draws=draws, rules=[{k:v for k,v in c.items() if k not in ("values","softness_offset")}
                                            for c in selected])
            if args.others:
                result["older"] = cross_check(args.ce, selected)
        result["trial"] = rehearse(args.ce, args.out)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, KeyError, ValueError, struct.error, zipfile.BadZipFile, zlib.error) as error:
        p.error(str(error))
