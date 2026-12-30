"""Synthetic crossings for the offline Roman2 scene selector."""
import hashlib
from pathlib import Path
import tempfile
import unittest

from roman2_scene import analyze, read


def poll(index, x, y):
    return dict(game_ms=str(index*100), frame=str(index*3), phase="driving-back",
                game_x=str(x), game_y=str(y), game_z=str(18 + max(0, y+220)*.08),
                mission="1", instances="1", control="1", cut_ms="0", stick_x="0", stick_y="0")


def observation(index, gap, kind):
    return dict(ms=str(index*100), frame=str(index*3), phase="driving-back",
                edge="none", gap_dm=str(gap), kind=str(kind))


class Scene(unittest.TestCase):
    def setUp(self):
        self.rows = [poll(i, 910, -108-2*i) for i in range(67)]
        self.rows.extend(poll(66+i, 910-i, -240) for i in range(1, 16))
        self.obs = [observation(1, 230, 4), observation(56, 90, 4),
                    observation(70, 38, 31), observation(80, 60, 4)]

    def test_sections_and_split(self):
        scene = analyze(self.rows, self.obs)
        self.assertEqual(scene["coverage"], "complete")
        hill, turn = scene["descent"], scene["junction"]
        self.assertEqual(hill["frames"], [3, 168])
        self.assertEqual(hill["ms"], 5500)
        self.assertEqual(hill["min_gap_m"], 23)
        self.assertEqual(turn["frames"], [168, 243])
        self.assertEqual(turn["path_m"], 35)
        self.assertEqual(turn["types"], [4, 31, 4])
        self.assertEqual(turn["min_gap_frame"], 210)
        self.assertEqual(turn["min_gap_m"], 3.8)

    def test_no_outcome_or_maneuver_filter(self):
        self.rows.append(dict(self.rows[-1], phase="depot", mission="0"))
        scene = analyze(self.rows, [observation(70, -1, 4)])
        self.assertEqual(scene["coverage"], "complete")
        self.assertEqual(scene["junction"]["types"], [4])
        self.assertIsNone(scene["junction"]["min_gap_m"])
        self.assertEqual(scene["descent"]["observations"], 0)
        self.assertEqual(scene["descent"]["max_observer_gap_ms"], 5500)

    def test_retain_missed_and_partial(self):
        self.assertEqual(analyze(self.rows[:1], [])["coverage"], "not reached")
        slow = analyze(self.rows[:20], [])
        self.assertFalse(slow["descent"]["complete"])
        self.assertNotIn("junction", slow)
        early = analyze(self.rows[:-1], self.obs)
        self.assertEqual(early["coverage"], "partial")
        self.assertTrue(early["descent"]["complete"])
        self.assertFalse(early["junction"]["complete"])

    def test_ambiguous_evidence(self):
        for obs in (self.obs*2, self.obs[::-1], self.obs[1:]+self.obs[:1],
                    [dict(self.obs[1], frame="169")], [dict(self.obs[1], ms="9999")]):
            with self.assertRaises(ValueError):
                analyze(self.rows, obs)
        for update in (dict(stick_x="1"), dict(control="0"), dict(game_z="nan"),
                       dict(game_x="916"), dict(frame="10"), dict(phase="back")):
            with self.assertRaises(ValueError):
                analyze(self.rows[:9] + [dict(self.rows[9], **update)] + self.rows[10:], [])
        with self.assertRaises(ValueError):
            analyze(self.rows[:8] + self.rows[12:], [])

    def test_different_exit(self):
        side = self.rows[:57] + [poll(56+i, 910-i, -220) for i in range(1, 16)]
        with self.assertRaisesRegex(ValueError, "different exit"):
            analyze(side, [])

    def test_first_approach_only(self):
        for before, after in ((922, 920), (922, 922)):
            rows = [poll(0, before, -109), poll(1, after, -111)]
            rows += [poll(i, 922-i, -109) for i in range(2, 13)]
            rows += [dict(r, game_ms=str(i*100), frame=str(i*3))
                     for i, r in enumerate(self.rows, 13)]
            with self.assertRaisesRegex(ValueError, "different approach"):
                analyze(rows, [])

    def test_changed_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = b"phase\nreturn\n"
            csv = root / "trajectory.csv"
            csv.write_bytes(data)
            (root / "README.md").write_text("trajectory " + hashlib.sha256(data).hexdigest())
            self.assertEqual(read(root, "trajectory"), [{"phase": "return"}])
            csv.write_bytes(data + b"back\n")
            with self.assertRaisesRegex(ValueError, "digest"):
                read(root, "trajectory")


if __name__ == "__main__":
    unittest.main()
