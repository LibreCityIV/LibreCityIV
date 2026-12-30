"""Reconstruct possible CE attachment consumers from private FoldInputs v1 records.

Run with --nv8 <common/shaders/win32_30_nv8> and a .bin frame, or the Frames
directory from a private capture. No GPU commands are modified.
The graph models pass-level resource versions and possible texture uses, not
pixel coverage, costs, physical Vulkan layouts or proof of a safe discard.
Numbers identify attachment runs in scene_passes.py, never game addresses.

Like the RAGE temporary target pools and Granite/Filament lifetime analysis,
keep a resource live until its last user. v1 has no cross-frame dependencies,
so pool pairs and unread writes are only proposals for further measurement.

Each output is a potentially written attachment. carry is the next such
version of that subresource (a partial write can preserve the old data).
last_attachment records subsequent read-only bindings, last_sampler records
the last linked sampler. Opaque targets and inherited or mismatched bindings
are reported separately. An unresolved sampler is counted per draw and slot.
--probes reports single-TEX neighbours, disjoint intervals and overwritten
attachments. For the latter, only the previous store is under consideration,
never the draw itself. Validate identically sized memory requirements, actual
same-pixel UV, clear coverage, overlaps and history before modifying a frame.
--tone joins exact rage_postfx variants to .regs values at each draw.
The conditional RGB dependencies never replace the original graph edges.
--lifetime DRAW SLOT audits the suffix of one frame for a selected write
(0..3 colour, 4 depth). Counts are per attachment or sampler, not per draw.
Static sampler references are possible readers, even across a partial rewrite.
"""
import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass, field
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import struct
import sys

import frame_diff as fd
import gpu_shader_index as sm
import scene_passes as passes


REG_SIZE = 12 + 16*(256+224)
POST_SHA = "bb85684f8bc29d5018b005a211b04bf5f73cd9dc4874ad49c8cb7c5a423268f9"


def signatures(draw):
    s = draw.states["state.shader"].args
    return tuple((s[i+1], s[i+2] | s[i+3] << 32) for i in (0, 4))


def read_regs(path, count, digest=None):
    if path.stat().st_size != REG_SIZE*count:
        raise ValueError("register file size mismatch")
    regs = path.read_bytes()
    if digest and sha256(regs).hexdigest() != digest:
        raise ValueError("register file hash mismatch")
    for i in range(count):
        if struct.unpack_from("<3I", regs, i*REG_SIZE) != (i+1, 0, 0):
            raise ValueError("invalid draw register row")
    return regs


@dataclass(frozen=True)
class Tone:
    ps: int
    dof: int
    motion: int
    inputs: tuple
    static_tex: int

    def describe(self, node, draw, regs, sources):
        one = zero = None
        if regs is not None:
            base = (draw-1)*REG_SIZE + 12 + 256*16
            one = struct.unpack_from("<I", regs, base+self.dof*16+12)[0] == 0x3f800000
            zero = struct.unpack_from("<f", regs, base+self.motion*16)[0] == 0
        # A possible producer is not a guarantee of matching mips or contents.
        def origin(slot):
            return "/".join(map(str, sorted(sources.get(slot, ())))) or "?"
        return dict(tone_pass=node, draw=draw, vs=0, ps=self.ps,
                    dof=f"c{self.dof}.w", plus_one=one,
                    motion=f"c{self.motion}.x", motion_zero=zero,
                    static_tex=self.static_tex,
                    rgb_if_one=" ".join(f"s{s}={name}@{origin(s)}" for s, name in self.inputs))


def tone_catalog(data):
    """Only the NV8 family with the audited uniform select and REP loop.

    The private RGXA directory gives the register numbers and sampler names.
    In this family the false side of (dofBlur.w == 0) uses the center HDR
    sample. A few variants additionally mix BlurSampler after that select.
    """
    if sha256(data).hexdigest() != POST_SHA:
        return {}
    programs = {(r.stage, r.slot): r for r in sm.directory(data)}

    def signature(r):
        return r.size, sm.fnv64(data[r.offset:r.offset+r.size])

    result = {}
    vs = signature(programs["vs", 0])
    for ps in (12, 14, 16, 18, 24, 26, 28):
        rec = programs["ps", ps]
        pos = rec.params+1
        fields = {}
        for _ in range(data[rec.params]):
            kind, slot, length = struct.unpack_from("<HHB", data, pos)
            pos += 5
            fields[data[pos:pos+length-1].decode("ascii")] = kind, slot
            pos += length
        keep = ("HDRSampler", "BloomSampler", "AdapLumSampler", "BlurSampler")
        inputs = tuple(sorted((s, name) for name, (k, s) in fields.items() if k == 6 and name in keep))
        ops = samples(data[rec.offset:rec.offset+rec.size], "ps")
        result[vs, signature(rec)] = Tone(ps, fields["dofBlur"][1],
                                         fields["gDirectionalMotionBlurLength"][1],
                                         inputs, sum(n for n, _ in ops.values()))
    return result


def samples(code, stage):
    """SM3 static sampler uses. Count TEX instructions, not taps or executions."""
    if len(code) < 8 or len(code) % 4:
        raise ValueError("invalid SM3 size")
    words = struct.unpack(f"<{len(code)//4}I", code)
    if words[0] != {"ps": 0xffff0300, "vs": 0xfffe0300}[stage]:
        raise ValueError("SM3 stage mismatch")
    pos, count, special = 1, Counter(), set()
    while pos < len(words):
        word = words[pos]
        op = word & 65535
        if word == 65535 and pos+1 == len(words):
            return {slot: (n, slot not in special) for slot, n in count.items()}
        if op == 65534:  # Skip COMMENT including embedded CTAB.
            pos += 1 + ((word >> 16) & 32767)
            continue
        length = (word >> 24) & 15
        if op == 65535 or pos + length >= len(words):
            raise ValueError("truncated SM3 program")
        if op in (66, 93, 95):  # texld, texldd, texldl
            # A predicate or relative address changes the argument layout.
            if word & (1 << 28) or length != (5 if op == 93 else 3):
                raise ValueError("unexpected texture operands")
            reg = words[pos+3]
            kind = (reg >> 28) & 7 | (reg >> 8) & 24
            slot = reg & 2047
            if kind != 10 or reg & (1 << 13) or slot >= (16 if stage == "ps" else 4):
                raise ValueError("invalid sampler register")
            count[slot] += 1
            if op != 66 or word & 0x00ff0000:
                special.add(slot)
        pos += 1 + length
    raise ValueError("missing SM3 END")


class Shaders:
    def __init__(self, path):
        self.path = path
        files, self.index = sm.index(path)
        self.tone = {}
        for name in files:
            if name.lower() == "rage_postfx.fxc":
                self.tone.update(tone_catalog((path/name).read_bytes()))
        self.cache = {}

    def __call__(self, stage, args):
        size, lo, hi = args
        key = (stage, size, lo | hi << 32)
        if key not in self.cache:
            matches = self.index.get(key, [])
            if not matches:
                raise ValueError("unknown shader, cannot rule out texture reads")
            programs = set()
            for item in matches:
                with (self.path/item["file"]).open("rb") as stream:
                    stream.seek(item["offset"])
                    programs.add(stream.read(size))
            if len(programs) != 1:
                raise ValueError("ambiguous shader bytes")
            code, = programs
            if len(code) != size or sm.fnv64(code) != key[2]:
                raise ValueError("changed shader file")
            self.cache[key] = samples(code, stage)
        return self.cache[key]


# D3D9 SetTexture identifies a parent, whereas SetRenderTarget binds a surface.
# Snapshot its parent generation at bind time. The game's guest surface handle
# often retires immediately and gets reused BEFORE its first draw.
@dataclass(frozen=True)
class Surface:
    token: int
    parent: tuple
    level: int
    face: int = -1


# No replay across an unmodelled reader, transfer or state restoration.
BARRIERS = {
    "dev_get_render_target_data", "sc_get_front_buffer_data", "dev_update_texture",
    "dev_update_surface", "dev_stretch_rect", "dev_color_fill", "dev_reset",
    "dev_begin_state_block", "dev_end_state_block", "sb_apply",
    "surf_lock_rect", "surf_unlock_rect", "tex_lock_rect", "tex_unlock_rect",
    "cube_lock_rect", "cube_unlock_rect", "tex_generate_mip_sublevels",
}


class Bindings:
    def __init__(self, draw):
        self.context = (draw.call.tid, draw.call.args[0])
        self.epoch = defaultdict(int)
        self.registered, self.views, self.bound, self.textures = {}, {}, {}, {}
        self.held = {}
        self.by_token = defaultdict(set)
        self.cleared = set()

    def key(self, va):
        return va, self.epoch[va]

    def event(self, event):
        op, a = event.op, event.args
        if op in BARRIERS or (op == "dev_set_render_state" and a[1:] == (154, 0x7fa05000)):
            raise ValueError(f"unmodelled side effect {op} at {event.seq}")
        if op in ("register", "retire"):
            self.epoch[a[0]] = event.seq
            self.registered.pop(a[0], None)
            self.views.pop(a[0], None)
            if op == "register" and a[2] == 3:
                self.registered[a[0]] = (a[1], self.key(a[9]) if a[9] else None)
        elif op == "acquire" and a[2] == 3:
            # wrap_real_obj can populate a parent on a previously parentless
            # GetRenderTarget/GetDepthStencilSurface wrapper. The handle
            # generation stays the same. Level/face still need a getter.
            va, token, _, parent, refs = a
            old = self.registered.get(va)
            key = self.key(parent) if parent else None
            if (event.hr or not va or not token or refs < 2 or
                    not old and self.epoch[va] or
                    old and (old[0] != token or old[1] and old[1] != key)):
                raise ValueError(f"ambiguous surface acquire at {event.seq}")
            self.registered[va] = token, key
        elif op in ("tex_get_surface_level", "cube_get_cubemap_surface"):
            if event.hr or not a[-1]:
                return
            va = a[-1]
            known = self.views.get(va)
            reg = self.registered.get(va)
            if reg and reg[1] != self.key(a[0]):
                raise ValueError(f"conflicting surface parent at {event.seq}")
            if reg:
                ref = Surface(*reg, a[-2], a[1] if op.startswith("cube") else -1)
                if known and known != ref:
                    raise ValueError(f"conflicting surface level at {event.seq}")
                self.views[va] = ref
                for slot, handle in self.held.items():
                    if handle == (self.key(va), ref.token):
                        self.bound[slot] = ref
        elif op in ("dev_get_render_target", "dev_get_depth_stencil_surface"):
            if event.hr or not a[-1]:
                return
            if (event.tid, a[0]) != self.context:
                raise ValueError(f"ambiguous {op} at {event.seq}")
            slot = a[1] if op == "dev_get_render_target" else 4
            va = a[-1]
            reg = self.registered.get(va)
            if reg:
                # The getter itself ties this handle to the bound object.
                # A repeating 32-bit native token by itself never does.
                ref = self.attachment(slot, reg[0])
                view = self.views.get(va)
                if (self.bound.get(slot) and self.bound[slot].token != reg[0] or
                        ref and (reg[1] and reg[1] != ref.parent or view and view != ref)):
                    raise ValueError(f"conflicting attachment getter at {event.seq}")
                if ref:
                    self.views[va] = ref
                self.bound[slot] = ref or view
                self.held[slot] = self.key(va), reg[0]
        elif op in ("dev_set_texture", "dev_set_depth_stencil_surface", "dev_set_render_target", "dev_clear"):
            if event.hr or (event.tid, a[0]) != self.context:
                raise ValueError(f"ambiguous {op} at {event.seq}")
            if op == "dev_set_texture":
                self.textures[a[1]] = (a[3], self.key(a[2]))
                if a[2] and a[3]:
                    self.by_token[a[3]].add(self.key(a[2]))
            elif op == "dev_clear":
                # A draw snapshot cannot prove full coverage by Clear.
                if a[1] == 0:
                    for slot, ref in self.bound.items():
                        if ref and a[3] & (2 if slot == 4 else 1):
                            self.cleared.add(ref)
            else:
                slot = a[1] if op == "dev_set_render_target" else 4
                ref = self.views.get(a[-2])
                self.bound[slot] = ref if ref and ref.token == a[-1] else None
                self.held[slot] = self.key(a[-2]), a[-1]

    def attachment(self, slot, token):
        ref = self.bound.get(slot)
        if ref and ref.token == token and self.key(ref.parent[0]) == ref.parent:
            return ref
        return None

    def texture(self, slot, token):
        binding = self.textures.get(slot)
        if binding and binding[0] == token and self.key(binding[1][0]) == binding[1]:
            return binding[1]
        # A sampler may be inherited from a previous frame. Recover its parent
        # only if the same native texture was observed in a different slot
        # this frame, without aliases, retirement or guest-address reuse.
        if not binding and len(self.by_token.get(token, ())) == 1:
            parent, = self.by_token[token]
            if self.key(parent[0]) == parent:
                return parent
        return None


@dataclass
class Output:
    node: int
    slot: int
    desc: tuple
    ref: Surface
    edges: dict = field(default_factory=dict)
    carry: int = 0
    clear_before_next: bool = False
    feedback: bool = False
    history: bool = False
    last_attachment: int = 0
    pool_after: int = 0
    pool_slot: int = -1
    ambiguous: bool = False

    @property
    def last_sampler(self):
        return max((k[0] for k in self.edges), default=0)

    @property
    def end(self):
        return max(self.node, self.last_sampler, self.last_attachment)

    def use(self, node, stage, slot, n, plain, extent, full):
        edge = self.edges.setdefault((node, stage, slot),
                                     dict(user=node, stage=stage, sampler=slot, draws=0,
                                          tex_ops_max=0, local_probe=True))
        edge["draws"] += 1
        edge["tex_ops_max"] = max(n, edge["tex_ops_max"])
        # One ordinary TEX is necessary but does not prove same-pixel UV or
        # exact sampling. Do not infer this from full viewport or size alone.
        edge["local_probe"] &= (node == self.node+1 and stage == "ps" and n == 1
                                and plain and full and self.desc[:2] == extent
                                and self.desc[3] == 0 and self.ref.level == 0 and self.ref.face == -1)

    def row(self):
        return dict(producer=self.node, slot="z" if self.slot == 4 else str(self.slot),
                    width=self.desc[0], height=self.desc[1], format=self.desc[2],
                    parent_known=self.ref.level >= 0, mip=self.ref.level, face=self.ref.face,
                    ambiguous=self.ambiguous,
                    last_sampler=self.last_sampler,
                    last_attachment=self.last_attachment, carry=self.carry, history=self.history,
                    feedback=self.feedback, pool_after=self.pool_after, pool_slot=self.pool_slot,
                    dead_review=bool(not self.ambiguous and self.clear_before_next and not self.edges and
                                     not self.last_attachment and not self.feedback),
                    edges=list(self.edges.values()))


def pool(outputs):
    """Greedy compatible interval reuse, excluding depth, shadows and history."""
    grouped = defaultdict(list)
    for out in outputs:
        grouped[out.ref.parent].append(out)
    # A parent can have many levels or versions. Only consider unambiguous
    # temporary targets with exactly one write and an observed later read.
    slots = defaultdict(list)
    for versions in grouped.values():
        out = versions[0]
        if (len(versions) != 1 or out.ambiguous or out.history or out.feedback or out.slot == 4 or
                out.ref.level or out.ref.face != -1 or out.desc[3] or
                out.desc[2] == 114 and out.desc[:2] == (1024, 1024) or not out.last_sampler):
            continue
        available = slots[out.desc]
        for i, previous in enumerate(available):
            if previous.end < out.node:
                out.pool_after = previous.node
                out.pool_slot = previous.slot
                available[i] = out
                break
        else:
            available.append(out)


class Lifetime:
    """Audit a single attachment in the existing replay. Never infer a full overwrite."""
    def __init__(self, number, slot):
        self.number, self.slot = number, slot
        self.target = None
        self.counts = Counter()
        self.first = {}

    def event(self, e, state):
        if e.op in ("register", "retire") and e.args[0] == self.target.parent[0]:
            self.counts["parent_boundary"] += 1
        if e.op != "dev_clear":
            return
        for slot in range(5):
            if not e.args[3] & (6 if slot == 4 else 1):
                continue
            held = state.held.get(slot)
            if held and held[0][0] == held[1] == 0:
                continue
            ref = state.attachment(slot, held[1]) if held else None
            self.attachment(slot, ref, None, "clear")

    def attachment(self, slot, ref, desc, kind):
        # A missing parent can still be excluded by role or an incompatible
        # surface description. Clear itself does not include that description.
        if ref:
            relation = "same" if ref == self.target else "other_view"
        elif ((slot == 4) != (self.slot == 4) or
              desc and all(desc[:3]) and desc != self.desc):
            relation = "opaque_incompatible"
        else:
            relation = "opaque_possible"
        self.counts[f"{kind}_{relation}"] += 1

    def samplers(self, draw, state, stage, slots, bias, uses):
        for slot, token in enumerate(slots):
            if not token:
                continue
            parent = state.texture(slot+bias, token)
            if not parent:
                relation = "unknown"
            elif slot+bias not in state.textures:
                # Another slot's token is a hint, never a proof of identity.
                relation = "inferred"
            else:
                relation = "same_parent" if parent == self.target.parent else "other_parent"
            key = ("tex_" if slot in uses else "inactive_") + relation
            self.counts[key] += 1
            if slot in uses and key not in self.first:
                self.first[key] = dict(draw=draw.number, stage=stage, slot=slot)

    def report(self, draws):
        if not self.target:
            raise ValueError("requested draw has no resolved writable attachment at this slot")
        return dict(draw=self.number, slot=self.slot, desc=self.desc, mip=self.target.level,
                    face=self.target.face, following_draws=draws-self.number,
                    counts=dict(self.counts), first=self.first, future="unknown")


def analyze(events, shaders, regs=None, lifetime=None):
    if not events[-1].args[0] or events[-1].hr:
        raise ValueError("empty frame or failed Present")
    outputs, previous, prior_reads = [], {}, set()
    producers = defaultdict(list)
    tone, catalog = [], getattr(shaders, "tone", {})
    linked = missing = unbound = start = 0
    state = None
    audit = Lifetime(*lifetime) if lifetime else None
    for node, (((rt, ds), _), group) in enumerate(groupby(passes.runs(events), key=lambda r: r[0]), 1):
        writes = {}
        for _, _, draw in group:
            if state is None:
                state = Bindings(draw)
            for e in events[start:draw.call.seq-1]:
                state.event(e)
                if audit and audit.target:
                    audit.event(e, state)
            start = draw.call.seq
            states = draw.states
            sh = states["state.shader"].args
            variant = catalog.get(signatures(draw)) if catalog else None
            sources = defaultdict(set) if variant else None
            vp = states["state.viewport"].args
            extent = rt[0][1:3]
            rect = (0, 0, *extent)
            full = vp[:4] == rect and (not vp[6] or vp[7:11] == rect)
            sampled = set()
            for stage, index, slots, bias in (("vs", 0, sh[12:], 257),
                                              ("ps", 4, states["state.tex"].args, 0)):
                uses = shaders(stage, sh[index+1:index+4])
                if audit and audit.target:
                    audit.samplers(draw, state, stage, slots, bias, uses)
                for slot, (n, plain) in uses.items():
                    token = slots[slot]
                    if not token:
                        unbound += 1
                        continue
                    parent = state.texture(slot+bias, token)
                    if not parent:
                        missing += 1
                        continue
                    sampled.add(parent)
                    refs = previous.get(parent)
                    if not refs:
                        prior_reads.add(parent)
                        continue
                    # SetTexture cannot identify the LOD or cube face. Treat
                    # all written subresources of this epoch as potentially read.
                    if any(output.ambiguous for output in refs.values()):
                        missing += 1
                    for output in refs.values():
                        if output.ambiguous:
                            continue
                        output.use(node, stage, slot, n, plain, extent, full)
                        if variant and stage == "ps":
                            sources[slot].add(output.node)
                        linked += 1
            if variant:
                tone.append(variant.describe(node, draw.number, regs, sources))
            for slot, item in enumerate((*rt, ds)):
                if not item[0]:
                    continue
                depth = states["state.depth"].args
                if slot == 4:
                    test = states["state.test"].args
                    ops = test[:3] + (test[5:8] if test[3] else ())
                    writable = (depth[6] and depth[7]) or (
                        depth[11] and depth[15] and any(op != 1 for op in ops))  # KEEP
                else:
                    writable = states[("state.rt01", "state.rt23")[slot//2]].args[(slot % 2)*8+6] & 15
                ref = state.attachment(slot, item[0])
                if audit:
                    if (draw.number, slot) == (audit.number, audit.slot) and writable and ref:
                        audit.target, audit.desc = ref, item[1:]
                    elif audit.target and draw.number > audit.number:
                        audit.attachment(slot, ref, item[1:], "write" if writable else "bound")
                if not ref:
                    # Do not link an anonymous native pointer across runs
                    # even if its value repeats (pointer reuse).
                    ref = Surface(item[0], (0, (node, item[0])), -1)
                refs = previous.setdefault(ref.parent, {})
                part = ref.level, ref.face
                old = refs.get(part)
                if old and old.ref != ref:
                    raise ValueError("surface identity changed within a texture generation")
                if old and old.node != node and not writable:
                    old.last_attachment = node
                if writable:
                    if ref not in writes:
                        if old:
                            old.carry = node
                            old.clear_before_next = ref in state.cleared
                        out = Output(node, slot, item[1:], ref, history=ref.parent in prior_reads)
                        refs[part] = writes[ref] = out
                        outputs.append(out)
                        if ref.level < 0:
                            # A new anonymous write might be a reissued view.
                            # Token equality can veto an edge, never prove one.
                            for possible in producers.pop(ref.token, ()):
                                possible.ambiguous = True
                        else:
                            producers[ref.token].append(out)
                    out = writes[ref]
                    if ref.parent in sampled:
                        out.feedback = True
                    state.cleared.discard(ref)
    for e in events[start:]:
        state.event(e)
        if audit and audit.target:
            audit.event(e, state)
    pool(outputs)
    graph = dict(frame=events[0].frame, passes=node, linked=linked,
                 unresolved=missing, unbound=unbound, tone=tone, outputs=[out.row() for out in outputs])
    if audit:
        graph["lifetime"] = audit.report(events[-1].args[0])
    return graph


def summary(graph):
    writes = graph["outputs"]
    edges = [e for write in writes for e in write["edges"]]
    return {k: v for k, v in graph.items() if k not in ("outputs", "tone")} | dict(
        writes=len(writes), opaque=sum(not w["parent_known"] for w in writes),
        edges=len(edges), local_probes=sum(e["local_probe"] for e in edges),
        reuse_probes=sum(bool(w["pool_after"]) for w in writes),
        feedback=sum(w["feedback"] for w in writes), dead_review=sum(w["dead_review"] for w in writes))


def probes(graph):
    """Keep pass numbers, never binding addresses or original shader data."""
    outputs = {(w["producer"], w["slot"]): w for w in graph["outputs"]}

    def row(out, kind, other, sampler=""):
        return {k: graph[k] for k in ("run", "scene", "frame") if k in graph} | dict(
            probe=kind, producer=out["producer"], slot=out["slot"], width=out["width"],
            height=out["height"], format=out["format"], last_sampler=out["last_sampler"],
            last_attachment=out["last_attachment"], carry=out["carry"],
            other=other, ps_sampler=sampler)

    for w in graph["outputs"]:
        for edge in w["edges"]:
            if edge["local_probe"]:
                yield row(w, "local", edge["user"], edge["sampler"])
        if w["pool_after"]:
            prev = outputs[w["pool_after"], str(w["pool_slot"])]
            yield row(prev, "reuse", w["producer"])
        if w["dead_review"]:
            yield row(w, "store", w["carry"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nv8", type=Path, required=True)
    parser.add_argument("source", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--summary", action="store_true", help="CSV counts only")
    group.add_argument("--probes", action="store_true", help="CSV candidates for measurement")
    group.add_argument("--tone", action="store_true", help="CSV tone draws, requires .regs")
    group.add_argument("--lifetime", type=int, nargs=2, metavar=("DRAW", "SLOT"),
                       help="JSON suffix counts for one frame, slots 0..3 colour or 4 depth")
    args = parser.parse_args()
    try:
        shaders = Shaders(args.nv8)
        def frame(path, events, item=None):
            side = path.with_suffix(".regs")
            regs = None
            if args.tone or (not args.probes and not args.summary and not args.lifetime and side.exists()):
                regs = read_regs(side, events[-1].args[0], item["regs_sha256"] if item else None)
            g = analyze(events, shaders, regs, args.lifetime)
            if args.lifetime:
                return dict(frame=g["frame"], **g["lifetime"])
            return dict(run=item["run"], scene=item["scene"], **g) if item else g

        if args.source.is_file():
            frames = [frame(args.source, fd.read(args.source))]
        else:
            if args.lifetime:
                raise ValueError("--lifetime requires one .bin frame")
            frames = [frame(args.source/r["run"]/r["scene"]/r["frame"], ev, r)
                      for r, ev in passes.reference_frames(args.source)]
        if args.summary or args.probes or args.tone:
            if args.tone:
                rows = [{k: g[k] for k in ("run", "scene", "frame") if k in g} | item
                        for g in frames for item in g["tone"]]
                if not rows:
                    raise ValueError("no recognized rage_postfx VS0 / tone PS pair")
            elif args.summary:
                rows = list(map(summary, frames))
            else:
                rows = [probe for g in frames for probe in probes(g)]
            if not rows:
                return
            writer = csv.DictWriter(sys.stdout, rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        else:
            print(json.dumps(frames, indent=2))
    except (ValueError, KeyError, OSError, struct.error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
