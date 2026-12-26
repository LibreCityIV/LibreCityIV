#!/usr/bin/env python3
"""Index SM3 fragments in one FXC folder, or match a Fold8 frame against that index.

The JSON lists candidates, including duplicate offsets. A match does not establish
which asset was opened, whether pixels survived or what TEXCOORD2.x contained.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import sys
from typing import NamedTuple

import frame_diff


FAMILIES = ("gta_rmptfx_litsprite", "gpuptfx_update")
# post.LAYOUT, without the final-pass assumptions or dependency on NumPy/OpenCV.
REG_HEADER = struct.Struct("<III")
VECTOR = struct.Struct("<4f")
REG_BYTES = REG_HEADER.size + (256 + 224) * VECTOR.size


def fnv64(code):
    value = 14695981039346656037
    for octet in code:
        value = ((value ^ octet) * 1099511628211) & 0xffffffffffffffff
    return value


class Program(NamedTuple):
    stage: str
    slot: int
    count_offset: int
    params: int
    offset: int
    size: int


def directory(data):
    """Include empty slots and the parameter span before each SM3 program."""
    pos = 0

    def take(n):
        nonlocal pos
        start = pos
        pos += n
        if pos > len(data):
            raise ValueError("truncated RGXA shader directory")
        return data[start:pos]

    if take(4) != b"rgxa":
        raise ValueError("expected RGXA")
    for stage, version in (("vs", 0xfffe0300), ("ps", 0xffff0300)):
        count_offset = pos
        for slot in range(take(1)[0]):
            params = pos
            for _ in range(take(1)[0]):
                length = take(5)[4]  # uint16 kind, uint16 index, uint8 name bytes
                if not take(length).endswith(b"\0"):
                    raise ValueError("unterminated RGXA parameter")
            size, copy = struct.unpack("<HH", take(4))
            if size != copy:
                raise ValueError("inconsistent RGXA lengths")
            if size:
                code = take(size)
                if (size < 8 or size % 4 or code[:4] != struct.pack("<I", version)
                        or code[-4:] != struct.pack("<I", 0xffff)):
                    raise ValueError(f"invalid {stage} SM3 boundaries at slot {slot}")
            yield Program(stage, slot, count_offset, params, pos-size, size)


def fragments(data):
    """Follow the FoldInputs RGXA directory. A version marker inside CTAB is not a shader."""
    for rec in directory(data):
        if rec.size:
            code = data[rec.offset:rec.offset+rec.size]
            yield (rec.stage, rec.size, fnv64(code)), rec.offset, rec.slot


def index(path):
    """Extend peer_inputs.shader_names to both stages and all DWORD-aligned lengths."""
    paths = sorted(path.iterdir()) if path.is_dir() else [path]
    files, candidates = {}, defaultdict(list)
    for fx in paths:
        if fx.suffix.lower() != ".fxc" or not fx.is_file():
            continue
        data = fx.read_bytes()
        stats = dict(sha256=sha256(data).hexdigest(), vs=0, ps=0)
        files[fx.name] = stats
        for key, pos, slot in fragments(data):
            candidates[key].append(dict(file=fx.name, offset=pos, slot=slot))
            stats[key[0]] += 1
    if not files:
        raise ValueError("expected an FXC file or a directory containing *.fxc")
    return files, candidates


def describe(key, candidates):
    stage, size, value = key
    matches = candidates.get(key, [])
    status = "ambiguous" if len(matches) > 1 else "single" if matches else "unmatched"
    return dict(stage=stage, bytes=size, fnv64=f"{value:016x}", candidates=matches,
                status=status if size else "unbound")


def draw_row(draw, candidates):
    for event in (draw.call, *draw.states.values()):
        if event.hr or event.op == "state.missing":
            raise ValueError(f"draw {draw.number}: {event.op} hr=0x{event.hr:08x}")
    states = draw.states
    shader = states["state.shader"].args
    row = dict(draw=draw.number, seq=draw.call.seq, render_pass=draw.render_pass,
               rt0=states["state.rt01"].args[0],
               depth=dict(zip(frame_diff.STATES["state.depth"], states["state.depth"].args)),
               blend=dict(zip(frame_diff.STATES["state.viewport"][11:15],
                              states["state.viewport"].args[11:15])))
    for stage, start, textures in (("vs", 0, shader[12:]), ("ps", 4, states["state.tex"].args)):
        token, size, low, high = shader[start:start+4]
        if bool(token) != bool(size) or (not size and (low or high)):
            raise ValueError(f"draw {draw.number}: inconsistent {stage} signature")
        key = stage, size, (high << 32) | low
        row[stage] = dict(describe(key, candidates), id=token, textures=textures)
    return row


def add_registers(path, rows):
    if path.stat().st_size != len(rows) * REG_BYTES:
        raise ValueError("register count differs from frame")
    digest = sha256()
    with path.open("rb") as stream:
        for row in rows:
            data = stream.read(REG_BYTES)
            if len(data) != REG_BYTES or REG_HEADER.unpack_from(data) != (row["draw"], 0, 0):
                raise ValueError(f"draw {row['draw']}: register order or HRESULT")
            digest.update(data)
            for name, slot in (("vs_c227", 227), ("ps_c209", 256 + 209)):
                values = VECTOR.unpack_from(data, REG_HEADER.size + slot * VECTOR.size)
                row[name] = [v if math.isfinite(v) else str(v) for v in values]
    return digest.hexdigest()


def report(fxc, frame=None, regs=None):
    return match(*index(fxc), frame, regs)


def match(files, candidates, frame=None, regs=None):
    if regs and (not frame or regs != frame.with_suffix(".regs")):
        raise ValueError("use --regs with the matching .regs sibling of --frame")
    if not frame:
        return dict(files=files, shaders=[describe(key, candidates) for key in sorted(candidates)])
    events = frame_diff.read(frame)
    if events[-1].hr:
        raise ValueError(f"frame.end hr=0x{events[-1].hr:08x}")
    rows = [draw_row(draw, candidates) for draw in frame_diff.draws(events)]
    result = dict(files=files, frame=events[0].frame, bin_sha256=sha256(frame.read_bytes()).hexdigest(),
                  counts={}, family_draws={}, draws=rows)
    if regs:
        result["regs_sha256"] = add_registers(regs, rows)
    for stage in ("vs", "ps"):
        result["counts"][stage] = Counter(row[stage]["status"] for row in rows)
    # Keep shared stages visible. Do not equate a VS-only hit with a matched PS.
    for family in FAMILIES:
        hits = Counter()
        for row in rows:
            stages = [stage for stage in ("vs", "ps")
                      if any(c["file"].lower() == family + ".fxc" for c in row[stage]["candidates"])]
            if stages:
                hits["+".join(stages)] += 1
        result["family_draws"][family] = hits
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fxc", type=Path, required=True, help="FXC file or one win32_30_nv8 folder")
    parser.add_argument("--frame", type=Path, help="complete Fold8 v1 .bin; omit for index only")
    parser.add_argument("--regs", type=Path, help="matching .regs to include VS c227 and PS c209")
    args = parser.parse_args(argv)
    try:
        result = report(args.fxc, args.frame, args.regs)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    json.dump(result, sys.stdout, allow_nan=False)
    print()


if __name__ == "__main__":
    main()
