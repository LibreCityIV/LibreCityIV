#!/usr/bin/env python3
"""Check one Fold8 D3D9 frame, dump its JSONL records, or compare two frames."""
import argparse
from collections import Counter
from itertools import zip_longest
import json
from pathlib import Path
import re
import struct
import sys
from typing import NamedTuple

RECORD = struct.Struct("<QQIIII48s16I")
BRIDGE = Path(__file__).resolve().parents[2] / "runtime/d3d9_bridge"
DRAW = {"dev_draw_" + name + suffix for name in ("primitive", "indexed_primitive")
        for suffix in ("", "_up")}
BIND = {"dev_set_" + name for name in ("render_target", "depth_stencil_surface", "texture",
        "vertex_declaration", "vertex_shader", "pixel_shader", "stream_source", "indices")}
# These API results are counts, flags or other values, not HRESULTs.
SCALAR = set("addref release get_resource_type d3d9_get_adapter_count d3d9_get_adapter_mode_count "
             "dev_get_number_of_swap_chains dev_get_available_texture_mem tex_get_level_count "
             "tex_set_lod tex_get_lod".split())
RT = "id width height format msType msQuality colorWrite usage".split()
STATES = {
    "state.rt01": [f"rt{i}.{k}" for i in (0, 1) for k in RT],
    "state.rt23": [f"rt{i}.{k}" for i in (2, 3) for k in RT],
    "state.depth": ("ds.id width height format msType msQuality zEnable zWrite zFunc depthBias "
                    "slopeBias stencilEnable stencilFunc ref mask writeMask").split(),
    "state.test": ("stencilFail stencilZFail stencilPass twoSidedStencil ccwFunc ccwFail ccwZFail "
                   "ccwPass alphaTest alphaFunc alphaRef cull fill clipping clipPlaneMask srgbWrite").split(),
    "state.viewport": ("x y width height minZ maxZ scissorEnable left top right bottom blendEnable "
                       "srcBlend dstBlend blendOp multisampleMask").split(),
    "state.shader": ("vs.id vs.bytes vs.fnvLo vs.fnvHi ps.id ps.bytes ps.fnvLo ps.fnvHi decl.id "
                     "ib.id ib.bytes ib.format").split() + [f"vsTex{i}.id" for i in range(4)],
    "state.tex": [f"psTex{i}.id" for i in range(16)],
    **{f"state.vb{n}": [f"vb{i}.{k}" for i in range(n, n + 4)
                        for k in ("id", "offset", "stride", "freq")] for n in range(0, 16, 4)},
}
GROUPS = list(STATES)
EXTRA = {
    "frame.begin": "version", "frame.end": "draws dropped", "state.missing": "",
    "register": "va native.id kind width height depth format usage length parent_va",
    "retire": "va native.id kind", "acquire": "va native.id kind parent_va owned_refs",
    "shader_fnv1a": "va native.id bytes fnv32",
    "stage_span": "va native.id span offset size flags",
    "stage_lock": "va native.id offset size flags spans mapped",
    "stage_unlock": "va native.id offset size", "stage_drop": "slot spans reason",
    "input.key": "dik down", "input.axis": "pad_axis value", "input.button": "pad_button down",
    "dev_set_viewport_host": "dev_va x y width height minZ maxZ",
    "dev_set_scissor_rect_host": "dev_va left top right bottom",
}


def schema():
    # FOLD8_OP stores parameters in declaration order. Bind appends a native ID.
    header = (BRIDGE / "dxvk_backend.h").read_text(encoding="utf-8")
    fields = {}
    for op, params in re.findall(r"gta4_dxvk_(\w+)\(([^()]*)\);", header):
        fields[op] = [re.search(r"\w+$", p.strip())[0] for p in params.split(",") if p != "void"]
        if op in BIND:
            fields[op].append("native.id")
    fields.update({op: names.split() for op, names in EXTRA.items()})
    return {**fields, **STATES}


FIELDS = schema()
GUEST = set(("va guest_obj guest_hwnd override_hwnd src_surf dst_surf dest_surf_va rt_surf surf "
             "src_tex dst_tex parent_va d3d_guest_va out_va").split())
for kind in "dev d3d sc tex cube voltex vol surf vb ib buf decl vs ps sb q".split():
    GUEST.update((kind + "_va", "out_" + kind + "_va"))


class Event(NamedTuple):
    ns: int
    tid: int
    frame: int
    seq: int
    op: str
    hr: int
    args: tuple


def read(path):
    if path.suffix == ".part":
        raise ValueError("unfinished capture (.part)")
    size = path.stat().st_size
    if size % RECORD.size or not 2 <= size // RECORD.size <= 196609:
        raise ValueError(f"invalid capture size {size} bytes, expected complete 144-byte records")
    events = []
    for i, row in enumerate(RECORD.iter_unpack(path.read_bytes()), 1):
        ns, tid, frame, seq, hr, count, raw, *words = row
        if seq != i or not frame or (events and events[0].frame != frame):
            raise ValueError(f"record {i} has invalid seq={seq} or frame={frame}")
        op, nul, tail = raw.partition(b"\0")
        if not nul or any(tail) or not re.fullmatch(rb"[A-Za-z0-9._-]+", op):
            raise ValueError(f"invalid op at seq={seq}")
        op = sys.intern(op.decode("ascii"))
        if count > 16 or (op in FIELDS and count != len(FIELDS[op])):
            raise ValueError(f"invalid argc={count} for {op} at seq={seq}")
        if (op == "frame.begin") != (i == 1) or (op == "frame.end") != (i == size // RECORD.size):
            raise ValueError(f"invalid frame.begin or frame.end at seq={seq}")
        events.append(Event(ns, tid, frame, seq, op, hr, tuple(words[:count])))
    if events[0].args != (1,) or events[0].hr:
        raise ValueError("expected frame.begin version 1")
    draws, dropped = events[-1].args
    if dropped:
        raise ValueError(f"partial frame {frame}, dropped={dropped}, draws={draws}")
    return events


class Draw(NamedTuple):
    number: int
    render_pass: int
    call: Event
    states: dict


def draws(events):
    # Input and background resource operations can interleave with a state snapshot.
    pending, ordered = {}, []
    for e in events:
        if e.op in DRAW:
            states = {}
            pending[e.tid] = states
            ordered.append((e, states))
        elif e.op.startswith("state."):
            states = pending.get(e.tid)
            if states is None or e.op in states or e.op not in STATES and e.op != "state.missing":
                raise ValueError(f"unexpected {e.op} at seq={e.seq}")
            states[e.op] = e
    expected = events[-1].args[0]
    if len(ordered) != expected:
        raise ValueError(f"frame.end draws={expected}, observed {len(ordered)}")
    render_pass, last = 0, None
    for number, (call, states) in enumerate(ordered, 1):
        targets = ()
        if list(states) != ["state.missing"]:
            if list(states) != GROUPS[:8] + [k for k in GROUPS[8:] if k in states]:
                raise ValueError(f"invalid state groups for draw={number} seq={call.seq}")
            targets = tuple(states[k].args[i] for k in GROUPS[:2] for i in (0, 8))
            targets += (states["state.depth"].args[0],)
        if targets != last:
            render_pass += 1
            last = targets
        yield Draw(number, render_pass, call, states)


def names(e):
    return FIELDS[e.op] if e.op in FIELDS else [f"arg{i}" for i in range(len(e.args))]


class Normalizer:
    """Preserve zero, aliasing and repeated bindings independently of numeric addresses."""

    def __init__(self):
        self.ids = {}
        self.count = Counter()

    def label(self, kind, value):
        key = (kind, value)
        if key not in self.ids:
            self.count[kind] += 1
            self.ids[key] = kind + str(self.count[kind])
        return self.ids[key]

    def new_object(self, e):
        for kind, token in zip(("G", "N"), e.args):
            self.ids.pop((kind, token), None)

    def fields(self, e):
        result = {}
        if e.op == "register":
            self.new_object(e)
        for k, v in zip(names(e), e.args):
            if k.endswith(".id") and v:
                v = self.label("N", v)
            elif k in GUEST and v:
                v = self.label("G", v)
            elif k.endswith("_va"):
                v = int(bool(v))  # transient guest memory (rect, matrix, UP data, etc.)
            elif k == "frame_num":
                continue
            elif k == "slot" and e.op == "stage_drop":
                v = self.label("slot", v)
            result[k] = v
        return result


def draw_ids(events, matching_commands):
    # Identical command streams give an unambiguous link from each setter's native
    # ID to its Get* readback. Otherwise number bindings by their first draw use.
    norm = Normalizer()
    for e in events:
        if e.op in DRAW:
            yield norm
        elif matching_commands and (e.op in BIND or e.op in ("register", "acquire", "retire")):
            norm.fields(e)
        elif e.op == "register":
            norm.new_object(e)


def describe(path, events, calls):
    ops = Counter(e.op for e in events)
    failures = Counter((e.op, e.hr) for e in events if e.op not in SCALAR and e.hr & 0x80000000)
    unresolved = sum(1 for e in events if e.op in BIND and not e.args[-1] and
                     e.args[2 if e.op in ("dev_set_texture", "dev_set_stream_source", "dev_set_render_target") else 1])
    modes, shaders = Counter(), set()
    mrt = masked = z_without_ds = unknown = 0
    for draw in calls:
        s = draw.states
        if "state.missing" in s or any(e.hr for e in s.values()):
            unknown += 1
            continue
        rt, z, sh = (s[k].args for k in ("state.rt01", "state.depth", "state.shader"))
        writes = [s[k].args[i + 6] & 15 for k in GROUPS[:2] for i in (0, 8) if s[k].args[i]]
        mrt += len(writes) > 1
        masked += bool(writes) and not any(writes)
        z_without_ds += bool(z[6]) and not z[0]
        modes[f"{rt[1]}x{rt[2]} fmt={rt[3]} rgba={rt[6]:x} ds={z[3]} z={z[6]}/{z[7]}/{z[8]}"] += 1
        shaders.add((sh[1:4], sh[5:8]))
    print(f"{path.name} OK frame={events[0].frame} events={len(events)} draws={len(calls)} "
          f"passes={calls[-1].render_pass if calls else 0} present=0x{events[-1].hr:08x} "
          f"ppm={'yes' if path.with_suffix('.ppm').is_file() else 'missing'}")
    print(f"failed={sum(failures.values())} unresolved_binds={unresolved} shader_pairs={len(shaders)}")
    print(f"mrt={mrt} all_color_masked={masked} z_without_ds={z_without_ds} unknown_state={unknown}")
    for (op, hr), n in failures.most_common():
        print(f"  {n} × {op} hr=0x{hr:08x}")
    for mode, n in modes.most_common(8):
        print(f"  {n} × {mode}")
    print("events", " ".join(f"{op}={n}" for op, n in ops.most_common()))


def delta(a, b, na, nb):
    if a is None or b is None or a.op != b.op:
        return f"{a.op if a else '<end>'} → {b.op if b else '<end>'}"
    x, y = na.fields(a), nb.fields(b)
    fields = [f"{k}={x.get(k)}→{y.get(k)}" for k in x.keys() | y.keys() if x.get(k) != y.get(k)]
    if a.hr != b.hr:
        fields.append(f"hr=0x{a.hr:08x}→0x{b.hr:08x}")
    return a.op + " " + ", ".join(sorted(fields)) if fields else ""


def compare(left, right, da, db):
    # Compare commands and effective draw state independently. An extra setter need
    # not affect any draw. Record order within each draw is recovered by thread.
    def commands(events):
        return (e for e in events if not e.op.startswith(("state.", "input.", "frame.")))

    same = matching_commands = True
    for label, a, b in (("command", commands(left), commands(right)),
                        ("input", (e for e in left if e.op.startswith("input.")),
                         (e for e in right if e.op.startswith("input.")))):
        na, nb = Normalizer(), Normalizer()
        for i, (x, y) in enumerate(zip_longest(a, b), 1):
            diff = delta(x, y, na, nb)
            if diff:
                print(f"{label}={i} seq={x.seq if x else '-'}/{y.seq if y else '-'} {diff}")
                same = False
                if label == "command":
                    matching_commands = False
                break
        else:
            print(label, "equal")
    ids_a = draw_ids(left, matching_commands)
    ids_b = draw_ids(right, matching_commands)
    differences = {}
    for i, (x, y) in enumerate(zip_longest(da, db), 1):
        where = (f"draw={i} pass={x.render_pass if x else '-'}/{y.render_pass if y else '-'} "
                 f"seq={x.call.seq if x else '-'}/{y.call.seq if y else '-'} ")
        if not x or not y:
            differences.setdefault("args", where + ("draw added" if y else "draw removed"))
            break
        na, nb = next(ids_a), next(ids_b)
        diff = delta(x.call, y.call, na, nb)
        if diff:
            differences.setdefault("args", where + diff)
        if "state" not in differences:
            for k in [*GROUPS, "state.missing"]:
                if k in x.states or k in y.states:
                    diff = delta(x.states.get(k), y.states.get(k), na, nb)
                    if diff:
                        differences["state"] = where + diff
                        break
        if len(differences) == 2:
            break
    if differences:
        print(*differences.values(), sep="\n")
        same = False
    else:
        print("draws equal")
    if left[-1].hr != right[-1].hr:
        print(f"present hr=0x{left[-1].hr:08x}→0x{right[-1].hr:08x}")
        same = False
    return same


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path, nargs="?")
    parser.add_argument("--jsonl", action="store_true", help="emit one JSON object per event of one frame")
    args = parser.parse_args()
    if args.jsonl and args.second:
        parser.error("--jsonl requires one frame")
    captures = []
    for path in (args.first, args.second):
        if not path:
            continue
        try:
            events = read(path)
            calls = list(draws(events))
        except (ValueError, OSError, struct.error) as exc:
            parser.error(f"{path.name} {exc}")
        if args.jsonl:
            norm = Normalizer()
            for e in events:
                print(json.dumps(dict(frame=e.frame, seq=e.seq, monotonic_ns=e.ns,
                                      thread=norm.label("T", e.tid), op=e.op, hr=f"0x{e.hr:08x}",
                                      args=norm.fields(e))))
            return 0
        describe(path, events, calls)
        captures.append((events, calls))
    if args.second:
        (a, da), (b, db) = captures
        return int(not compare(a, b, da, db))
    return 0


if __name__ == "__main__":
    sys.exit(main())
