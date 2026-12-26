"""Validate trigger provenance and avoid confusing edge refusals with a drawn wave."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import scene_audit


class WalkTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.events = [
            "docks_walk ms=900 site=21 material=97 offset=.35 wet=1",
            "step_raw ms=1000 player=1 step=1 mode=3 material=97 foot=1",
            "ripple_contact ms=1000 player=1 step=1 material=97 wheel=0 active=1 result=edge",
            "step_raw ms=1490 player=1 step=2 mode=3 material=97 foot=0",
            "ripple_contact ms=1490 player=1 step=2 material=97 wheel=0 active=1 result=created",
            "foot_capture first=100 ms=1490 step=2 material=97 trigger=contact",
            "ripple_submit ms=1500 subject=3 player=1 feet=1 wheels=0 total=1 vertices=6",
            "docks_leg ms=5000 leg=1 mode=4",
            "docks_leg ms=9100 leg=2 mode=3",
            "docks_end ms=14600 crossed=1 site=21 material=97 along=2.3",
        ]

    def audit(self, lines):
        (self.root/"run.log").write_text("".join("IvTrial : "+s+"\n" for s in lines))
        return scene_audit.docks(self.root, "ripples")

    def test_refused_first(self):
        result = self.audit(self.events)
        self.assertEqual(result["first"], 100)
        self.assertEqual(result["outcomes"], {"edge": 1, "created": 1})
        self.assertEqual(result["legs"], 3)
        for i, a, b in [(2, "step=1", "step=3"), (4, "player=1", "player=0"),
                        (5, "1490 step=2", "1000 step=1"), (6, "total=1", "total=2"),
                        (7, "mode=4", "mode=3"), (9, "crossed=1", "crossed=0")]:
            lines = list(self.events)
            lines[i] = lines[i].replace(a, b)
            with self.assertRaises((ValueError, KeyError)):
                self.audit(lines)

    def test_no_contact(self):
        result = self.audit([self.events[0], self.events[1].replace("mode=3", "mode=1"), self.events[-1]])
        self.assertIsNone(result["first"])
        self.assertEqual(result["submits"], 0)

    def test_normal_walk_control(self):
        lines = [r.replace("mode=3 material", "mode=2 material").replace("active=1", "active=0")
                 .replace("result=edge", "result=off eligible=0").replace("result=created", "result=off eligible=1")
                 for r in self.events if "ripple_submit" not in r]
        def verify(rows):
            (self.root/"run.log").write_text("".join("IvTrial : "+s+"\n" for s in rows))
            return scene_audit.docks(self.root, "stock")
        self.assertEqual(verify(lines)["first"], 100)
        with self.assertRaises(ValueError):
            verify([r.replace("eligible=0", "eligible=1") for r in lines])

    @patch("scene_audit.check_image", return_value=(2040, 1540))
    def test_skip_replay_preserves_both_walks(self, _):
        lines = ["IvTrial : track_skip ms=800 loaded=1 free=0"]
        for i in range(2):
            ms = 1000+i*30000
            lines.append(f"IvTrial : docks_walk ms={ms} site={21+i} material=97 offset=0 wet=1")
            for j in range(5):
                slot = i*5+j
                lines += [f"IvTrial : docks_photo ms={ms+500+j*620} slot={slot} first={slot+100} along=0.1",
                          f"Dumped frame #{slot+100} to /shot-{slot}-0.p6"]
            lines += [f"IvTrial : docks_leg ms={ms+6500} leg=1 mode=3",
                      f"IvTrial : docks_leg ms={ms+13000} leg=2 mode=2",
                      f"IvTrial : docks_end ms={ms+19530} crossed=1 site={21+i} material=97 along=2.3"]
        def verify(text):
            (self.root/"run.log").write_text(text)
            return scene_audit.docks(self.root, "stock", film=True)
        text = "\n".join(lines)
        result = verify(text)
        self.assertEqual([s["site"] for s in result["sites"]], [21, 22])
        self.assertEqual(result["tracking"]["status"], "skipped")
        for a,b in (("free=0","free=1"), ("mode=2","mode=4"), ("site=22","site=21"), ("first=107","first=106")):
            with self.assertRaises(ValueError):
                verify(text.replace(a,b))


if __name__ == "__main__":
    unittest.main()
