"""Create a dry run or one private, paired CE experiment. Never install files.

Keep every original NV8 program and pass intact. A new named pass selects
a new PS only for the WPFL rule pointing at that name. Actual CE loading,
technique selection and any use of cached shaders must be checked in game.
"""
import argparse
import json
from pathlib import Path
import struct
import zlib

from depth import need
import phase_rules as wp
from visual_assets import checked_path, digest, export_bundle, rollback_test
import visual_phase as fx
from visual_shaders import directory, fnv64, fragments

TRIALS = {
    # Unique names occupying exactly the same space as draw_soft including NUL.
    "fog": ("fog_alpha", "fog", "smoke_new_plumes", (0, 3, 3, 2, 2)),
    "ped_breath": ("br_phase1", "blend", "steam_anim", (1, 8, 48, 7, 7)),
}
DEFAULT = "draw_soft"
# grcore/Effect.cpp (ptfxwiz 7bbb505). Only the pinned one-pass, no-state layout.
PASSES = (("draw_old", 0, 1), ("draw", 1, 1), (DEFAULT, 2, 2), ("draw_screenspace", 3, 1),
          ("unlit_draw", 4, 3), ("unlit_draw_soft", 5, 4), ("unlit_draw_screenspace", 6, 3))


def technique(name, vs, ps):
    label = name.encode("ascii") + b"\0"
    return bytes([len(label)]) + label + bytes([1, vs, ps, 0])


def extend(src, name, mode):
    """Retain PS 0..4, including the empty first slot. Copy the PS2 bindings."""
    records = list(directory(src))
    vs = [r for r in records if r.stage == "vs"]
    ps = [r for r in records if r.stage == "ps"]
    need(len(vs) == 7 and len(ps) == 5 and not ps[0].size, "unexpected slots")
    target = ps[2]
    need((target.offset, target.size) == (fx.PS_OFFSET, fx.PS_SIZE), "unexpected PS2")
    old = src[target.offset:target.offset+target.size]
    need(fnv64(old) == fx.PS_FNV, "wrong source PS")
    program = fx.edit_ps(old, mode)
    params = src[target.params:target.offset-fx.LENGTHS.size]
    extra = params + fx.LENGTHS.pack(len(program), len(program)) + program
    count, end = target.count_offset, ps[-1].offset + ps[-1].size
    tail = b"".join(technique(*p) for p in PASSES)
    split = len(src)-len(tail)-1
    need(split > end and src[split:] == bytes([len(PASSES)]) + tail, "unexpected pass table")
    need(name.encode("ascii")+b"\0" not in src, "technique already present")
    result = (src[:count] + bytes([len(ps)+1]) + src[count+1:end] + extra
              + src[end:split] + bytes([len(PASSES)+1]) + tail + technique(name, 2, len(ps)))
    # Re-read complete record boundaries and prove original offsets and hashes.
    expected = list(fragments(src))
    expected.append((("ps", len(program), fnv64(program)), end+len(params)+4, len(ps)))
    need(list(fragments(result)) == expected, "shader directory changed outside new PS")
    need(result[end+len(extra):split+len(extra)] == src[end:split], "parameter table changed")
    return result, expected[-1]


def rename(body, offset, name):
    old, new = DEFAULT.encode()+b"\0", name.encode("ascii")+b"\0"
    need(0 <= offset <= wp.VIRTUAL-len(old) and body.startswith(old, offset), "wrong technique")
    need(len(old) == len(new) and new not in body, "invalid or occupied name")
    need(body.count(struct.pack("<I", 0x50000000+offset)) == 1, "shared technique")
    return body[:offset] + new + body[offset+len(old):]


def redirect(original, body, rule):
    name, _, texture, frames = TRIALS[rule]
    before = wp.rules(body, locations=True)
    target, = [r for r in before if r["name"] == rule]
    need(len(before) == 240 and target["effects"] == [rule] and target["blend"] == 0
         and target["texture"] == texture and target["frames"] == frames, "review target rule")
    offset = target["technique_offset"]
    revised = rename(body, offset, name)
    packed = original[:12] + zlib.compress(revised, 9)
    again = zlib.decompress(packed[12:])
    need(again == revised and again[wp.VIRTUAL:] == body[wp.VIRTUAL:], "changed physical data")
    target["technique"] = name
    need(wp.rules(again, techniques=(DEFAULT, name), locations=True) == before,
         "unexpected WPFL changes")
    return packed, offset


def prepare(ce, rule, out=None):
    need(rule in TRIALS, "unknown rule")
    name, mode, _, _ = TRIALS[rule]
    src = checked_path(ce, fx.ASSET).read_bytes()
    need(digest(src) == fx.FXC_SHA256, "expected original NV8 FXC")
    original, body = wp.load(ce)
    fxc, ((_, size, key), pos, slot) = extend(src, name, mode)
    packed, offset = redirect(original, body, rule)
    changes = {fx.ASSET: fxc, wp.ASSET: packed}
    files = []
    for path, data in changes.items():
        source = src if path == fx.ASSET else original
        rollback_test(path, source, data)
        files.append(dict(path=path.as_posix(), source_sha256=digest(source),
                          sha256=digest(data), bytes=len(data)))
    report = dict(rule=rule, technique=name, technique_offset=offset, vs=2, ps=slot,
                  ps_offset=pos, ps_bytes=size, ps_fnv64=f"{key:016x}", files=files)
    if out is not None:
        export_bundle(out, {"ce": ce}, changes, report)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ce", required=True, type=Path)
    p.add_argument("--rule", required=True, choices=TRIALS)
    p.add_argument("--out", type=Path, help="new directory in temporary storage, otherwise dry run")
    args = p.parse_args()
    try:
        print(json.dumps(prepare(args.ce, args.rule, args.out), indent=2))
    except (OSError, ValueError, struct.error, zlib.error) as error:
        p.error(str(error))
