"""Synthetic IV resource names, model rows and v3 loose placements."""
from collections import Counter
import math
from pathlib import Path
import struct
import tempfile
import unittest

from fragment_survey import definitions, groups, instances, model_id, pose_changes, survey


def pose(x=0, angle=0):
    half = math.radians(angle) / 2
    return struct.pack("<7f", x, 0, 0, 0, 0, math.sin(half), math.cos(half))


def wpl(*poses):
    header = struct.pack("<II60x", 3, len(poses))
    return header + b"".join(p + struct.pack("<I16x", model_id("stand")) for p in poses)


class Survey(unittest.TestCase):
    def test_sections(self):
        self.assertEqual(model_id("AdDeR"), 0xb779a091)
        rows = list(definitions("objs\nBoard, A\nend\n2dfx\nboard, 0\nend\nmlo\nstand, 1"))
        self.assertEqual(rows, [("objs", ("board", "a"))])
        self.assertNotEqual(rows, list(definitions("tobj\nBoard, A")))
        with self.assertRaises(ValueError):
            groups("fragments\ngroup root {\nchild {\nminDamageForce 1\n")

    def test_header_and_extent(self):
        for data in (b"", bytes(68), wpl(pose())[:-1], wpl(pose(math.nan)), wpl(bytes(28))):
            with self.assertRaises(ValueError):
                list(instances(data))
        self.assertEqual(len(list(instances(wpl(pose()) + bytes(48)))), 1)

    def test_pose_pairing(self):
        before = Counter([("location", pose())])
        for angle, turns in [(0, 0), (360, 0), (.4, 0), (1, 1), (180, 1)]:
            after = Counter([("location", pose(.0003, angle))])
            lost, added, paired, changes = pose_changes(before, after)
            self.assertEqual((lost, added, paired, len(changes)), (1, 1, 1, turns))
            if turns:
                self.assertEqual(changes[0][0], "location")
                self.assertAlmostEqual(changes[0][1], angle, places=5)
        for other in [("elsewhere", pose()), ("location", pose(.02))]:
            self.assertEqual(pose_changes(before, Counter([other])), (1, 1, 0, []))

    def test_ambiguous_pairs(self):
        a = Counter({("site", pose()): 2})
        b = Counter({("site", pose(.001)): 1})
        self.assertEqual(pose_changes(a, b), (2, 1, 0, []))
        self.assertEqual(pose_changes(b, a), (1, 2, 0, []))
        self.assertEqual(pose_changes(a, a), (0, 0, 0, []))

    def test_update_does_not_add_unlisted_maps(self):
        with tempfile.TemporaryDirectory() as tmp:
            game = Path(tmp)
            data = game / "common/data"
            (data / "fragments").mkdir(parents=True)
            (data / "fragments/Stand.tune").write_text(
                "fragments\n{\n group stand {\n minDamageForce 1\n damageHealth 1\n child { }\n }\n}")
            (data / "gta.dat").write_text(
                "IDE platform:/DATA/MAPS/a.IDE\nIPL platform:/DATA/MAPS/a.IPL\n"
                "# IPL platform:/DATA/MAPS/b.IPL\n")
            for root, angle in [(game, 0), (game / "update", 180)]:
                maps = root / "pc/data/maps"
                maps.mkdir(parents=True)
                (maps / "a.ide").write_text("objs\nSTAND,sign\nend\n")
                (maps / "a.wpl").write_bytes(wpl(pose(0, angle)))
                (maps / "b.wpl").write_bytes(wpl(pose(), pose()))
            a, b = survey(game), survey(game, game / "update")
            self.assertEqual((a["overlay_wpl"], b["overlay_wpl"], b["instances"]), (0, 1, 1))
            self.assertEqual(pose_changes(a["placed"]["stand"], b["placed"]["stand"]),
                             (1, 1, 1, [("pc/data/maps/a.wpl", 180.)]))

            (maps / "a.wpl").unlink()
            (maps / "a.ide").write_text("objs\nother,sign\nend\n")
            c = survey(game, game / "update")
            self.assertNotIn("stand", c["rows"])
            self.assertEqual(a["placed"], c["placed"])

    def test_tune_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            game = Path(tmp)
            maps = game / "pc/data/maps"
            maps.mkdir(parents=True)
            (maps / "a.ide").write_text("objs\nstand,sign\nend")
            (maps / "a.wpl").write_bytes(wpl(pose()))
            for root, health in [(game, "1"), (game / "update", "2")]:
                tunes = root / "common/data/fragments"
                tunes.mkdir(parents=True)
                (tunes / "stand.tune").write_text(
                    "fragments\n{\ngroup root {\nminDamageForce 1\ndamageHealth "
                    + health + "\nchild { }\n}\n}")
            (game / "common/data/gta.dat").write_text(
                "IDE platform:/data/maps/a.ide\nIPL platform:/data/maps/a.ipl")
            a, b = survey(game), survey(game, game / "update")
            self.assertEqual(a["counts"], b["counts"])
            self.assertNotEqual(a["digests"], b["digests"])
            text = (tunes / "stand.tune").read_text()
            for value in ("", "x", "nan", "2\ndamageHealth 2"):
                with self.assertRaises(ValueError):
                    groups(text.replace("damageHealth 2", "damageHealth " + value))


if __name__ == "__main__":
    unittest.main()
