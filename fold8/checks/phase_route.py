"""Check recorded draws against the isolated CE variants, including a control.

Use --expect original on baseline and rollback, --expect trial on the one
changed set. Each set needs a unique match to the selected rule AND an
independent unchanged control. Exit 1 for a mismatch or insufficient evidence,
2 for invalid data. This does not measure pixel visibility or prove ownership.
Use original CE data as the reference for every run. Accept a full .regs
sidecar or inline sprite.regs. The exhaust probe keeps the original PS.
"""
import argparse
import csv
import json
from pathlib import Path
import struct
import zipfile
import zlib

from depth import need
import frame_diff
import phase_inputs
from phase_isolate import TRIALS, extend
import phase_rules as wp
import visual_archive
from visual_assets import checked_path, digest
import visual_phase as fx
import visual_shaders as sm


def programs(ce):
    src = checked_path(ce, fx.ASSET).read_bytes()
    need(digest(src) == fx.FXC_SHA256, "unexpected NV8 shader")
    result = {phase_inputs.PS: "original"}
    for rule, (name, mode, *_) in TRIALS.items():
        _, ((_, size, key), _, _) = extend(src, name, mode)
        result[size, key] = rule
    need(len(result) == len(TRIALS)+1, "ambiguous PS signatures")
    return result


def exhaust_rules(ce, rules):
    """Keep both vectors to detect partial changes or an incomplete rollback."""
    target, = [r for r in rules if r["name"] == wp.TARGET]
    original = target["values"]
    changed = (*original[:-1], 1.0)
    need(original[-1] == 4 and wp.match(original, rules) == [target]
         and not wp.match(changed, rules), "ambiguous exhaust probe in core")
    probe = dict(name=wp.TARGET + ".c66=1", values=changed)
    older = wp.cross_check(ce, [target, probe])
    need(all(min(group["min_different_of_8"].values()) > 0 for group in older.values()),
         "ambiguous exhaust probe in type 27")
    return [*rules, dict(probe, name=wp.TARGET)]


def compact_records(events, slots):
    need(list(slots) == [*range(64, 76), 256+66], "review sprite register layout")
    records = {}
    for event in events:
        if event.op != "sprite.regs":
            continue
        need(not event.hr and len(event.args) == 15, "invalid sprite.regs")
        n = event.args[0]
        need(0 < n <= events[-1].args[0] and n not in records, "invalid sprite.regs ordinal")
        records[n] = event
    return records


def compact_row(draw, records, rules):
    event = records.pop(draw.number, None)
    need(event and event.tid == draw.call.tid and
         draw.states["state.viewport"].seq < event.seq < draw.states["state.shader"].seq,
         "missing or misplaced sprite.regs")
    values = struct.unpack("<14f", struct.pack("<14I", *event.args[1:]))
    return dict(draw=draw.number, gSoftness=values[-2], hybrid=values[-1],
                candidates=[c["name"] for c in wp.match(values[:-1], rules)])


def observe(events, regs, slots, rules, signatures):
    need(not events[-1].hr and (regs is None or len(regs) == events[-1].args[0]*sm.REG_BYTES),
         "incomplete frame or regs")
    records = compact_records(events, slots) if regs is None else {}
    for draw in frame_diff.draws(events):
        shader = draw.states.get("state.shader")
        need(shader and not shader.hr, "missing shader state")
        s = shader.args
        vs = (s[1], s[2] | s[3] << 32)
        ps = (s[5], s[6] | s[7] << 32)
        if vs != phase_inputs.VS and ps not in signatures:
            continue
        need(vs == phase_inputs.VS and ps in signatures, "unexpected VS/PS pairing")
        state = sm.draw_row(draw, {})
        need(state["blend"] == dict(blendEnable=1, srcBlend=5, dstBlend=6, blendOp=1)
             and state["ps"]["textures"][0] and state["ps"]["textures"][12], "review blend or textures")
        row = (compact_row(draw, records, rules) if regs is None
               else wp.identify(regs, draw.number, slots, rules))
        need(row["hybrid"] == 0, "review HybridAdd")
        yield dict(frame=events[0].frame, program=signatures[ps], **row)
    need(not records, "unmatched sprite.regs")


def evaluate(rows, rule, trial):
    target = control = unexpected = 0
    for row in rows:
        names = row["candidates"]
        if len(names) != 1:
            unexpected += 1
            continue
        selected = names[0] == rule
        changed = trial and selected
        expected = rule if changed and rule != wp.TARGET else "original"
        wrong_softness = names[0] == wp.TARGET and row["gSoftness"] != (1 if changed else 4)
        if row["program"] != expected or wrong_softness:
            unexpected += 1
        elif selected:
            target += 1
        else:
            control += 1
    return dict(ok=bool(target and control and not unexpected), target=target,
                control=control, unexpected=unexpected, draws=rows)


def collect_draws(ce, paths, archive, rule=None):
    signatures = programs(ce)
    slots, rules = wp.registers(ce), wp.rules(wp.load(ce)[1])
    if rule == wp.TARGET:
        rules = exhaust_rules(ce, rules)
    rows = []

    def collect(path, reference=None):
        need(path.suffix == ".bin" and path.stem.isdecimal(), "expected FRAME.bin")
        events = frame_diff.read(path)
        need(events[0].frame == int(path.stem), "different frame number")
        registers = path.with_suffix(".regs")
        count = events[-1].args[0]
        need(count <= 4096, "invalid draw count")
        regs = None
        if reference or registers.exists() or registers.is_symlink():
            need(registers.stat().st_size == count*sm.REG_BYTES, "invalid register count")
            regs = registers.read_bytes()
        if reference:
            need(digest(path.read_bytes()) == reference["bin_sha256"]
                 and digest(regs) == reference["regs_sha256"], "unexpected reference input")
        rows.extend(observe(events, regs, slots, rules, signatures))

    if archive:
        for ref in csv.DictReader(visual_archive.REFERENCE.read_text().splitlines()):
            with visual_archive.inputs(archive, ref) as src:
                collect(src.with_suffix(".bin"), ref)
    else:
        for path in paths:
            collect(path)
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ce", required=True, type=Path)
    p.add_argument("--rule", required=True, choices=(*TRIALS, wp.TARGET))
    p.add_argument("--expect", required=True, choices=("original", "trial"))
    p.add_argument("--archive", type=Path, help="known reference set instead of local frames")
    p.add_argument("frames", nargs="*", type=Path)
    args = p.parse_args()
    if bool(args.archive) == bool(args.frames):
        p.error("provide either --archive or numbered frames with .regs siblings or sprite.regs")
    try:
        rows = collect_draws(args.ce, args.frames, args.archive, args.rule)
        result = evaluate(rows, args.rule, args.expect == "trial")
        print(json.dumps(result, indent=2, allow_nan=False))
        raise SystemExit(0 if result["ok"] else 1)
    except (OSError, KeyError, ValueError, struct.error, zipfile.BadZipFile, zlib.error) as error:
        p.error(str(error))
