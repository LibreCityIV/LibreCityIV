"""Portable synthetic tests of FoldInputs graph construction."""
import csv
import json
from pathlib import Path
import struct
import tempfile
import unittest

import frame_diff as fd
from frame_diff_test import pack
import graph_pixels as pixels
import render_graph as rg


def shader_ops(stage, signature):
    # Synthetic snapshots encode sampler mask and instruction count instead
    # of shipping programs. SM3 token parsing has a separate test.
    mask, count, _ = signature
    return {i: (count, True) for i in range(16) if mask & (1 << i)}


class TestGraph(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"test.bin"
        self.data = []
        self.emit("frame.begin", 1)
        self.count = 0

    def emit(self, op, *args):
        self.data.append(pack(len(self.data)+1, op, args))

    def bind(self, parent, target, level=0, face=-1):
        # The guest surface VA 777 is reused after every SetRenderTarget.
        self.emit("register", 777, target, 3, 64, 64, 0, 113, 1, 0, parent)
        if face < 0:
            self.emit("tex_get_surface_level", parent, level, 777)
        else:
            self.emit("cube_get_cubemap_surface", parent, face, level, 777)
        self.emit("dev_set_render_target", 1, 0, 777, target)
        self.emit("retire", 777, target, 3)

    def draw(self, output, *textures, mask=1, vs=False, count=1, size=64, inherited=False,
             stencil=None):
        if not inherited:
            for slot, (parent, token) in enumerate(textures):
                self.emit("dev_set_texture", 1, slot+(257 if vs else 0), parent, token)
        tex = tuple(token for _, token in textures)
        shader = (0, mask, count, 0) if tex else (0, 0, 0, 0)
        s = dict()
        s["state.rt01"] = (output, size, size, 113, 0, 0, 15, 1)
        if stencil:
            s["state.depth"] = (111, size, size, rg.passes.INTZ, 0, 0, 1, 0, 4, 0, 0, 1, 8, 7, 255, 255)
            s["state.test"] = stencil
        s["state.viewport"] = (0, 0, size, size)
        s["state.shader"] = (shader+(0,)*8+tex if vs else (0,)*4+shader)
        s["state.tex"] = () if vs else tex
        self.emit("dev_draw_primitive", 1, 5, 0, 2)
        self.count += 1
        for key in fd.GROUPS[:8]:
            args = s.get(key, ())
            self.emit(key, *args, *([0]*(16-len(args))))

    def events(self):
        end = pack(len(self.data)+1, "frame.end", (self.count, 0))
        self.path.write_bytes(b"".join([*self.data, end]))
        return fd.read(self.path)

    def graph(self):
        return rg.analyze(self.events(), shader_ops)

    def test_acquire_refines_surface_without_reusing_old_producer(self):
        self.bind(51, 101)
        self.draw(101)
        # Rewrap a live native attachment from GetRenderTarget. Its new
        # wrapper initially has no parent. The texture getter supplies it.
        self.emit("register", 778, 101, 3, 64, 64, 0, 113, 1, 0, 0)
        self.emit("dev_get_render_target", 1, 0, 778)
        self.emit("acquire", 778, 101, 3, 51, 2)
        self.emit("tex_get_surface_level", 51, 0, 778)
        self.bind(52, 102)
        self.draw(102)
        self.emit("dev_set_render_target", 1, 0, 778, 101)
        self.emit("retire", 778, 101, 3)
        self.draw(101)
        self.bind(53, 103)
        self.draw(103, (51, 201))
        a, _, b, _ = self.graph()["outputs"]
        self.assertEqual((a["last_sampler"], a["carry"], b["last_sampler"]), (0, 3, 4))

    def test_acquire_alone_cannot_identify_a_level(self):
        self.emit("acquire", 778, 101, 3, 51, 2)
        self.emit("dev_set_render_target", 1, 0, 778, 101)
        self.draw(101)
        self.bind(52, 102)
        self.draw(102, (51, 201))
        self.assertEqual(self.graph()["linked"], 0)

    def test_acquire_cannot_change_a_live_face(self):
        self.emit("register", 778, 101, 3, 64, 64, 0, 113, 1, 0, 51)
        self.emit("cube_get_cubemap_surface", 51, 0, 0, 778)
        self.emit("acquire", 778, 101, 3, 51, 2)
        self.emit("cube_get_cubemap_surface", 51, 1, 0, 778)
        self.draw(101)
        with self.assertRaisesRegex(ValueError, "conflicting surface"):
            self.graph()

    def test_acquire_after_retirement_requires_a_fresh_registration(self):
        self.bind(51, 101)
        self.emit("acquire", 777, 101, 3, 51, 2)
        self.draw(101)
        with self.assertRaisesRegex(ValueError, "acquire"):
            self.graph()

    def test_acquire_then_confirm_held_depth_level(self):
        self.draw(101)
        self.emit("acquire", 778, 111, 3, 0, 2)
        self.emit("dev_get_depth_stencil_surface", 1, 778)
        self.emit("acquire", 778, 111, 3, 51, 3)
        self.emit("tex_get_surface_level", 51, 0, 778)
        self.emit("retire", 778, 111, 3)
        events = self.events()
        state = rg.Bindings(next(fd.draws(events)))
        for e in events:
            state.event(e)
        self.assertEqual(state.attachment(4, 111), rg.Surface(111, (51, 0), 0))

    def test_acquire_does_not_revive_a_stale_parent(self):
        self.emit("register", 778, 101, 3, 64, 64, 0, 113, 1, 0, 51)
        self.emit("retire", 51, 201, 4)
        self.emit("register", 51, 201, 4, 64, 64, 0, 113, 1, 0, 0)
        self.emit("acquire", 778, 101, 3, 51, 2)
        self.emit("tex_get_surface_level", 51, 0, 778)
        self.emit("dev_set_render_target", 1, 0, 778, 101)
        self.draw(101)
        self.bind(52, 102)
        self.draw(102, (51, 201))
        with self.assertRaisesRegex(ValueError, "acquire"):
            self.graph()

    def test_opaque_overwrite_cannot_certify_an_old_edge(self):
        self.bind(51, 101)
        self.draw(101)
        self.bind(52, 102)
        self.draw(102)
        self.emit("dev_set_render_target", 1, 0, 779, 101)  # unknown view
        self.draw(101)
        self.bind(53, 103)
        self.draw(103, (51, 201))
        g = self.graph()
        self.assertEqual((g["linked"], g["unresolved"]), (0, 1))
        self.assertEqual(g["outputs"][0]["last_sampler"], 0)
        self.assertTrue(g["outputs"][0]["ambiguous"])

    def test_lifetime_distinguishes_unused_sampler_and_opaque_writes(self):
        self.bind(51, 101)
        self.draw(101)
        self.emit("dev_set_render_target", 1, 0, 778, 102)
        self.draw(102, (52, 202), (51, 201), mask=1, size=32)
        self.emit("dev_set_render_target", 1, 0, 779, 103)
        self.draw(103, (51, 201), vs=True)
        self.emit("dev_clear", 1, 0, 0, 2, 0, 0, 0)
        self.emit("dev_set_render_target", 1, 1, 0, 0)
        self.emit("dev_clear", 1, 0, 0, 1, 0, 0, 0)
        g = rg.analyze(self.events(), shader_ops, lifetime=(1, 0))
        a = g["lifetime"]
        self.assertEqual((a["following_draws"], a["future"]), (2, "unknown"))
        self.assertEqual(a["counts"], dict(write_opaque_incompatible=1, write_opaque_possible=1,
                         tex_other_parent=1, inactive_same_parent=1, tex_same_parent=1,
                         clear_opaque_incompatible=1, clear_opaque_possible=3))
        self.assertEqual(a["first"]["tex_same_parent"], dict(draw=3, stage="vs", slot=0))
        self.assertNotIn("777", json.dumps(g))
        with self.assertRaisesRegex(ValueError, "no resolved"):
            rg.analyze(self.events(), shader_ops, lifetime=(2, 0))

    def test_lifetime_preserves_possible_reads_through_next_write_and_retirement(self):
        self.bind(51, 101)
        self.draw(101)
        self.draw(101)
        self.bind(52, 102)
        self.emit("dev_set_texture", 1, 5, 51, 201)
        self.draw(102, (51, 201), inherited=True)
        self.draw(102, (51, 201))
        self.emit("retire", 51, 201, 4)
        self.draw(102, (51, 201), inherited=True)
        a = rg.analyze(self.events(), shader_ops, lifetime=(1, 0))["lifetime"]
        self.assertEqual(a["first"]["tex_same_parent"]["draw"], 4)
        self.assertEqual(a["counts"], dict(write_same=1, write_other_view=3, tex_inferred=1,
                         tex_same_parent=1, tex_unknown=1, parent_boundary=1))
        with self.assertRaisesRegex(ValueError, "no resolved"):
            rg.analyze(self.events(), shader_ops, lifetime=(6, 0))

    def test_depth_lifetime_counts_keep_and_second_face(self):
        self.emit("register", 778, 111, 3, 64, 64, 0, rg.passes.INTZ, 2, 0, 51)
        self.emit("tex_get_surface_level", 51, 0, 778)
        self.emit("dev_set_depth_stencil_surface", 1, 778, 111)
        self.emit("retire", 778, 111, 3)
        self.draw(101, stencil=(1, 1, 3))
        self.draw(101, stencil=(1, 1, 1))
        self.draw(101, stencil=(1, 1, 1, 1, 8, 1, 1, 3))
        self.emit("dev_clear", 1, 0, 0, 4, 0, 0, 0)
        a = rg.analyze(self.events(), shader_ops, lifetime=(1, 4))["lifetime"]
        self.assertEqual(a["counts"], dict(write_opaque_incompatible=2, bound_same=1,
                                          write_same=1, clear_same=1))
        with self.assertRaisesRegex(ValueError, "no resolved"):
            rg.analyze(self.events(), shader_ops, lifetime=(2, 4))

    def test_guest_surface_reuse_and_stale_sampler(self):
        self.bind(51, 101)
        self.draw(101)
        self.bind(52, 102)
        self.draw(102, (51, 201))
        self.bind(53, 103)
        self.draw(103, (52, 202), (51, 201))
        graph = self.graph()
        a, b, c = graph["outputs"]
        self.assertEqual(graph["linked"], 2)
        self.assertEqual((a["last_sampler"], b["last_sampler"]), (2, 3))
        self.assertTrue(a["edges"][0]["local_probe"])
        self.assertFalse(b["pool_after"])  # same pass as first's last use
        self.assertFalse(c["pool_after"])  # unclear lifetime without a use
        self.assertNotIn("777", json.dumps(graph))

    def test_pool_excludes_feedback_and_overlapping_users(self):
        for i in range(4):
            self.bind(51+i, 101+i)
            self.draw(101+i, *([(50+i, 200+i)] if i else []))
        self.bind(55, 105)
        self.draw(105, (55, 205), (54, 204), mask=3)
        self.bind(56, 106)
        self.draw(106, (55, 205))
        outs = self.graph()["outputs"]
        self.assertEqual([o["pool_after"] for o in outs], [0, 0, 1, 2, 0, 0])
        self.assertTrue(outs[4]["history"] and outs[4]["feedback"])

    def test_generation_invalidates_retired_texture(self):
        self.bind(51, 101)
        self.draw(101)
        self.emit("retire", 51, 201, 4)
        self.emit("register", 51, 201, 4, 64, 64, 0, 113, 1, 0, 0)
        self.bind(52, 102)
        self.draw(102, (51, 201))
        self.assertEqual(self.graph()["linked"], 0)

    def test_no_local_read_for_vs_mip_cube_scale_or_multitap(self):
        for option in ("vertex", "mip", "face", "scale", "multitap"):
            with self.subTest(option):
                self.data = self.data[:1]
                self.count = 0
                self.bind(51, 101, int(option == "mip"), 0 if option == "face" else -1)
                self.draw(101)
                self.bind(52, 102)
                self.draw(102, (51, 201), count=4 if option == "multitap" else 1,
                          size=32 if option == "scale" else 64, vs=option == "vertex")
                graph = self.graph()
                self.assertEqual(graph["linked"], 1)
                self.assertEqual(rg.summary(graph)["local_probes"], 0)

    def test_overwrite_observations_and_unmodelled_transfer(self):
        self.bind(51, 101)
        self.draw(101)
        self.bind(52, 102)
        self.draw(102)
        self.bind(51, 101)
        self.emit("dev_clear", 1, 0, 0, 1, 0, 0, 0)
        self.draw(101)
        first = self.graph()["outputs"][0]
        self.assertTrue(first["dead_review"])
        self.assertEqual(first["carry"], 3)
        self.emit("dev_get_render_target_data", 1, 777, 778)
        with self.assertRaisesRegex(ValueError, "side effect"):
            self.graph()

    def test_inherited_texture_and_anonymous_attachment(self):
        self.bind(51, 101)
        self.draw(101)
        # A sampler inherited from the preceding frame has no SetTexture.
        self.draw(102, (51, 201), inherited=True)
        graph = self.graph()
        self.assertEqual(graph["unresolved"], 1)
        self.assertEqual(rg.summary(graph)["opaque"], 1)
        self.assertFalse(list(rg.probes(graph)))

    def test_inherited_token_from_another_slot(self):
        self.bind(51, 101)
        self.draw(101)
        self.emit("dev_set_texture", 1, 5, 51, 201)
        self.draw(102, (51, 201), inherited=True)
        self.assertEqual(self.graph()["linked"], 1)
        self.emit("retire", 51, 201, 4)
        self.draw(103, (51, 201), inherited=True)
        self.assertEqual(self.graph()["unresolved"], 1)

    def test_tone_registers_are_per_draw_and_per_variant(self):
        # A synthetic PS28-like register layout, not PS12's c79.w/c80.x.
        tone = rg.Tone(28, 78, 79, ((2, "HDRSampler"),), 12)
        regs = bytearray(2*rg.REG_SIZE)
        for i in range(2):
            struct.pack_into("<I", regs, i*rg.REG_SIZE, i+1)
        off = rg.REG_SIZE + 12 + (256+78)*16 + 12
        struct.pack_into("<ff", regs, off, 1, .25)
        path = self.path.with_suffix(".regs")
        path.write_bytes(regs)
        data = rg.read_regs(path, 2)
        self.assertIsNone(tone.describe(2, 1, None, {})["plus_one"])
        self.assertFalse(tone.describe(2, 1, data, {})["plus_one"])
        row = tone.describe(2, 2, data, {2: {1}})
        self.assertTrue(row["plus_one"])
        self.assertFalse(row["motion_zero"])
        self.assertEqual(row["rgb_if_one"], "s2=HDRSampler@1")
        for value in (0x80000000, 0x3f800001, 0xbf800000, 0x7fc00000):
            struct.pack_into("<I", regs, off, value)
            self.assertFalse(tone.describe(2, 2, regs, {})["plus_one"])
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            rg.read_regs(path, 2, rg.sha256(regs).hexdigest())
        regs[rg.REG_SIZE] = 1
        path.write_bytes(regs)
        with self.assertRaisesRegex(ValueError, "invalid draw"):
            rg.read_regs(path, 2)
        self.assertEqual(rg.tone_catalog(b"unknown"), {})

    def test_published_tone_dependencies(self):
        with (rg.passes.EVIDENCE/"gpu-graph-tone.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        with (rg.passes.EVIDENCE/"gpu-graph-pixels.csv").open() as stream:
            pixels = list(csv.DictReader(stream))
        for row, trace in zip(rows, pixels, strict=True):
            for name in ("run", "scene", "frame", "tone_pass"):
                self.assertEqual(row[name], trace[name])
            self.assertEqual(row["draw"], trace["tone_draw"])
            self.assertEqual((row["vs"], row["ps"], row["static_tex"]), ("0", "12", "13"))
            self.assertEqual((row["dof"], row["plus_one"]), ("c79.w", "True"))
            self.assertEqual((row["motion"], row["motion_zero"]), ("c80.x", "True"))
            hdr, bloom, lum = (9, 18, 16) if row["scene"] == "flat" else (28, 37, 35)
            self.assertEqual(row["rgb_if_one"],
                             f"s2=HDRSampler@{hdr} s3=BloomSampler@{bloom} s4=AdapLumSampler@{lum}")

    def test_depth_lod_zero_and_different_scale(self):
        margin = min(pixels.margin(n, pixels.f32(1/n)) for n in pixels.SCREEN)
        self.assertGreater(margin, 0.48)
        self.assertLess(pixels.margin(2040, pixels.f32(1/1020)), 0)
        with (rg.passes.EVIDENCE/"gpu-graph-pixels.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        with (rg.passes.EVIDENCE/"post-frames.csv").open() as stream:
            source = list(csv.DictReader(stream))
        for row, frame in zip(rows, source, strict=True):
            self.assertEqual(row["tone_draw"], frame["tone_draw"])
            self.assertEqual(row["frame"], frame["frame"])
            self.assertLess(int(row["first_depth"]), int(row["tone_pass"]))
            self.assertGreater(int(row["last_depth"]), int(row["tone_pass"]))
            self.assertAlmostEqual(float(row["point_lod0_margin"]), margin, places=6)
            self.assertEqual(row["tone_other_extent"], "3")
            self.assertEqual(row["tone_hdr_tex"], "6")

    def test_published_probes(self):
        def table(name):
            with (rg.passes.EVIDENCE/f"{name}.csv").open() as stream:
                return list(csv.DictReader(stream))
        summary = table("gpu-graph-summary")
        probes = table("gpu-graph-probes")
        passes = table("scene-passes")
        self.assertEqual(len(summary), 8)
        for row in summary:
            frame = row["frame"]
            scene = [r for r in passes if r["frame"] == frame]
            self.assertEqual(int(row["passes"]), len(scene))
            found = [p for p in probes if p["frame"] == frame]
            for kind, field in (("local", "local_probes"), ("reuse", "reuse_probes"),
                                ("store", "dead_review")):
                self.assertEqual(sum(p["probe"] == kind for p in found), int(row[field]))
            pair, = (p for p in found if p["probe"] == "reuse")
            self.assertLess(int(pair["last_sampler"]), int(pair["other"]))
            for p in found:
                source, user = (scene[int(p[key])-1] for key in ("producer", "other"))
                for key in ("width", "height"):
                    self.assertEqual(source[key], p[key])
                    self.assertEqual(user[key], p[key])
                if p["probe"] == "local":
                    self.assertEqual(int(p["producer"])+1, int(p["other"]))
                    self.assertGreaterEqual(int(p["last_sampler"]), int(p["other"]))
                elif p["probe"] == "store":
                    self.assertEqual(p["last_sampler"], "0")
                    self.assertEqual(p["slot"], "z")
                else:
                    self.assertEqual(source["rt_formats"], user["rt_formats"])

    def test_sampler_parser(self):
        def encode(*words):
            return struct.pack(f"<{len(words)+2}I", 0xffff0300, *words, 0xffff)
        load = (0x03000042, 0x800f0000, 0x90e40000, 0xa0e40801)
        self.assertEqual(rg.samples(encode(0x0001fffe, 0xffff, *load, *load), "ps"),
                         {1: (2, True)})
        self.assertEqual(rg.samples(encode(0x0300005f, *load[1:]), "ps"), {1: (1, False)})
        with self.assertRaisesRegex(ValueError, "unexpected texture"):
            rg.samples(encode(0x02000042, *load[1:-1]), "ps")
        with self.assertRaisesRegex(ValueError, "invalid sampler"):
            rg.samples(encode(*load[:-1], 0x80e40000), "ps")


if __name__ == "__main__":
    unittest.main()
