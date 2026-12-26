"""Sprite spawn and layout controls without an executable, WPFL or PE tools."""
import struct
import unittest

import phase_source as ps


class SourceTest(unittest.TestCase):
    def test_hash_gate(self):
        with self.assertRaisesRegex(ValueError, "original CE"):
            ps.inspect(b"not an executable")

    def test_technique_stores_share_draw_field(self):
        sites = list(ps.technique_sites())
        ops = dict(sites)
        self.assertEqual(len(sites), len(ops))
        report = ps.technique(ops.get)
        self.assertEqual((report["index_base"], report["record_bytes"]), (1, 16))
        shader = ops[0x250356][2][1]
        member = ops[int(report["draw"], 16)][1][1]
        self.assertEqual(shader + member, report["index_offset"])
        self.assertEqual(report["name_offset"], shader + 8)
        for key, offset in (("stores_29", member), ("stores_30", shader+member)):
            self.assertEqual([ops[int(s, 16)][1][1] for s in report[key]], [offset, offset])

    def test_technique_rejects_changed_lookup_retry_and_selection(self):
        ops = dict(ps.technique_sites())
        for site, changed in (
                (0x24A54B, ("call", 0xBA61)), (0x24A565, ("add", "edx", 8)),
                (0x24A573, ("je", 0x24A5F1)), (0x24A5EE, ("mov", ("esi", 8, 4), "ecx")),
                (0x24C4FE, ("push", ("esi", 0x684, 4))), (0x24C537, ("call", 0)),
                (0x22950, ("dec", "eax")), (0x2EBBA, ("add", "eax", 0)),
                (0x2EBC4, ("movzx", "eax", ("eax", 12, 1)))):
            with self.subTest(site=hex(site)), self.assertRaisesRegex(ValueError, hex(site)):
                ps.technique({**ops, site: changed}.get)

    def test_random_successor_excludes_current(self):
        frames = (0, 3, 3, 2, 2)
        pairs = ps.initial(1 << 13, frames)
        self.assertEqual(pairs, [(x, y) for x in range(4) for y in range(4) if x != y])
        self.assertFalse(ps.classify(1 << 13, frames)["bit12"])

    def test_wrap_or_clamp_at_spawn_uses_high_not_last(self):
        self.assertEqual(ps.initial(0, (0, 3, 0, 2, 2)), [(0, 1), (1, 2), (2, 3), (3, 0)])
        flags = (1 << 22) | (1 << 21) | (1 << 12)
        frames = (1, 8, 48, 7, 7)
        result = ps.classify(flags, frames)
        self.assertTrue(result["bit12"] and result["bit21"] and result["ordinary"])
        self.assertEqual((result["equal_start"], result["start_pairs"]), ([8], 8))
        for bit in (11, 31):
            self.assertFalse(ps.classify(flags | (1 << bit), frames)["ordinary"])

    def test_unsupported_bounds(self):
        for frames in ((2, 1, 1, 2, 2), (0, 4, 4, 2, 2), (0, 1, 3, 2, 2), (0, 0, 0, 1, 1)):
            with self.assertRaises(ValueError):
                ps.initial(1 << 13, frames)

    def test_declaration_uses_widths_and_mappings(self):
        rows = [(0, 0, 12, 0), (1, 0, 12, 0), (2, 0, 4, 1)]
        rows += [(3, i, 16, 2) for i in range(5)]
        data = b"".join(struct.pack("<7I", 0, *r, 0, 0) for r in rows)
        types, usages = (2, 4, 3), (0, 3, 10, 5)
        self.assertEqual(ps.declaration(data, types, usages),
                         dict(stride=108, texcoord0=28, texcoord2_z=68))
        for raw, mapping in ((data[:-28], types), (data, (2, 4, 2))):
            with self.assertRaises(ValueError):
                ps.declaration(raw, mapping, usages)

    def test_rounding_at_shared_edges(self):
        cells = struct.pack("<8f", 0, 1, .5, 0, .5, 1, 1, 0)
        self.assertEqual(ps.uv_rounding(cells), dict(transitions=1, inexact=0, max_error=0))
        perturbed = struct.pack("<8f", 0, 1, .5, 0, .5, 1, 1-2**-24, 0)
        self.assertEqual(ps.uv_rounding(perturbed), dict(transitions=1, inexact=1, max_error=2**-24))
        with self.assertRaises(ValueError):
            ps.uv_rounding(bytes(16))


if __name__ == "__main__":
    unittest.main()
