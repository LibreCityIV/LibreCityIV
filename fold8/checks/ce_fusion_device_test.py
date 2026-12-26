"""Public checks for the new training run and the two shadow comparisons."""
import csv
import json
from pathlib import Path
import unittest

import shadow_gate


DATA = Path(__file__).resolve().parents[1]/"evidence"


def read(name):
    with (DATA/("ce-fusion-"+name+".csv")).open() as stream:
        return list(csv.DictReader(stream))


class DeviceEvidence(unittest.TestCase):
    def test_new_training_and_installed_control(self):
        manifest = json.loads((DATA/"ce-fusion-builds.json").read_text())
        previous = json.loads((DATA/"integrated-apks.json").read_text())["use"]
        base, gen, use, profile = (manifest[k] for k in ("baseline", "gen", "use", "training"))
        for key in ("apk_sha256", "runtime_sha256", "guest_symbols", "guest_bytes", "build_id"):
            self.assertEqual(base[key], previous[key])
        self.assertEqual(manifest["common"]["libdxvk_d3d9.so"], previous["dxvk_sha256"])
        self.assertEqual(len({entry["apk_sha256"] for entry in (base, gen, use)}), 3)
        self.assertEqual(gen["source_sha256"], use["source_sha256"])
        self.assertEqual(gen["build_id"], profile["training_build_id"])
        self.assertTrue(profile["checked_sum"])
        self.assertEqual(len(profile["sessions"]), 2)
        self.assertNotEqual(base["archive"]["signature"], profile["signature"])
        self.assertNotEqual(base["archive"]["profile_sha256"], profile["profile_sha256"])
        self.assertIsNone(gen["archive"]["profile_sha256"])
        self.assertEqual(use["archive"]["profile_sha256"], profile["profile_sha256"])
        for role in ("gen", "use"):
            entry = manifest[role]
            archive = entry["archive"]
            self.assertEqual(archive["mode"], role.upper())
            self.assertEqual(archive["opt"], "2")
            self.assertFalse(archive["thinlto"])
            self.assertEqual(archive["signature"], profile["signature"])
            self.assertEqual(entry["guest_symbols"], profile["merged"]["functions"])
            raw = (DATA/f"ce-fusion-{role}-shadow.csv").read_bytes()
            self.assertEqual(shadow_gate.report(raw), entry["shadow"])
        for session in profile["sessions"]:
            self.assertEqual(session["reviewed_hot_active"], 10)
            for key in ("functions", "counters"):
                self.assertEqual(session[key], profile["merged"][key])
            for key in ("with_nonzero_counter", "nonzero_counters"):
                self.assertLessEqual(session[key], profile["merged"][key])
                self.assertLessEqual(profile["merged"][key], sum(s[key] for s in profile["sessions"]))


if __name__ == "__main__":
    unittest.main()
