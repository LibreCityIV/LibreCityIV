"""Synthetic registration and control transitions, no EXE required."""
import struct
import unittest

import motion_handoff as handoff


class HandoffTest(unittest.TestCase):
    def test_registration_requires_unique_target(self):
        base, text, key = 0x400000, 0x1000, 0x1234567
        code = struct.pack("<BIBIBi", 104, base+text+15, 104, key, 232, 0x46e820-text-15)+bytes(8)
        self.assertEqual(handoff.registration(code, text, base, key), text+15)
        for bad in (code*2, code[1:], code[:10]+bytes(12)):
            with self.assertRaises(ValueError):
                handoff.registration(bad, text, base, key)

    def test_stop_sensor_and_images(self):
        data = handoff.report()
        self.assertEqual([x["sensor"] for x in data["playground"]], [0, 0, 0])
        self.assertEqual(data["stop"][0]["sensor"], 73)
        self.assertFalse(any(x["captures"] for x in data["playground"]+data["stop"]))

    def test_boundaries_and_partial_sensor(self):
        record = dict(first=18, last=90, logged_samples=73, releases=[dict(release=30)])
        run = dict(arm="A", capture=[[17, 18], [90, 91]], motion=record)
        self.assertEqual(handoff.coverage(run)["captures"], 2)
        record["logged_samples"] = 72
        with self.assertRaises(ValueError):
            handoff.coverage(run)

    def test_visual_reset_is_not_a_physical_velocity(self):
        for hz in (30, 60, 120):
            self.assertEqual(handoff.jump(hz, True), 0)
            self.assertAlmostEqual(handoff.jump(hz, False), .02*hz)


if __name__ == "__main__":
    unittest.main()
