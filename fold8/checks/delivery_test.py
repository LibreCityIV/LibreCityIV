"""Synthetic composition with one replaced buffer and unrelated clock origins."""
from io import StringIO
import unittest

import delivery
import present


LAYER = "1234 SurfaceView[com.gta4recomp.fold8/com.gta4recomp.MainActivity]@0(BLAST)#10"
BOOT = (1 << 56) + 71
MS = 1_000_000


def event(ms, name):
    return dict(name=name, ts=BOOT+ms*MS, pid=2 if name == "QueuePresentKHR" else 3)


def inputs():
    profile = "# version=1\n" + ",".join(present.FIELDS) + "\n"
    for i, t in enumerate([20, 53, 86, 119], 1):
        profile += f"{i},8,sc,1,0,{t*MS},{i},2,1,1,0,0,0,10,1,0,1\n"
    profile += "# dropped=0\n# limited=0\n# end=1\n"
    events = [event(21, "QueuePresentKHR"), event(24, f"setBuffer {LAYER} - 1"),
              event(25, f"latchBuffer {LAYER} - 1"), event(26, "NextFrameInterval 30_Hz"),
              event(54, "QueuePresentKHR"), event(87, "QueuePresentKHR"),
              event(90, f"setBuffer {LAYER} - 2"), event(91, f"setBuffer {LAYER} - 3"),
              event(92, f"latchBuffer {LAYER} - 3"), event(93, "NextFrameInterval 24_Hz")]
    display = [dict(ts=BOOT+20*MS), dict(ts=BOOT+86*MS)]
    return (StringIO(profile), [dict(ticks=2, lost=0, off=-BOOT, drift=52)], events, display)


class DeliveryTest(unittest.TestCase):
    def test_one_replacement(self):
        r = delivery.summarize(*inputs())
        self.assertEqual(r["queue"]["over_49_9_ms"], 0)
        self.assertEqual(r["latch"]["over_49_9_ms"], 1)
        self.assertEqual(r["max_paired_set_gap_ns"], MS)
        self.assertEqual(r["next_interval_hz"][24], dict(buffers=2, latched=1, replaced=1))
        self.assertFalse(r["gfx_window_shorter"])
        self.assertNotIn("latch_gaps", r)

    def test_compare_latched_pair_across_a_replacement(self):
        r = delivery.summarize(*inputs(), details=True)
        self.assertEqual(r["latch_gaps"], [
            dict(first=1, last=3, replaced=1, present_ns=66*MS,
                 queue_ns=66*MS, set_ns=67*MS, latch_ns=67*MS)])

    def test_late_latch_without_replacement_at_trace_boundary(self):
        blocks = [(60, [(1, 0)], MS), (60, [(2, 50*MS)], 51*MS),
                  (60, [(3, 99*MS)], 100*MS+900_000)]
        self.assertEqual(delivery.latch_gaps(blocks, [], {2: 49*MS}), [
            dict(first=1, last=2, replaced=0, present_ns=None,
                 queue_ns=None, set_ns=50*MS, latch_ns=50*MS)])

    def test_incomplete_or_wrong_layer(self):
        for i in [1, 2, 3, 4, 6, 8, 9]:
            with self.subTest(missing=i), self.assertRaises(ValueError):
                args = inputs()
                args[2].pop(i)
                delivery.summarize(*args)
        for last in [f"latchBuffer {LAYER} - 2", f"latchBuffer {LAYER}1 - 3"]:
            args = inputs()
            args[2][8]["name"] = last
            with self.assertRaises(ValueError):
                delivery.summarize(*args)

    def test_loss_drift_or_shorter_gfx(self):
        for key, value in [("ticks", 1), ("lost", 1), ("drift", 100_001)]:
            args = inputs()
            args[1][0][key] = value
            with self.assertRaises(ValueError):
                delivery.summarize(*args)
        args = inputs()
        args[-1][0]["ts"] -= 600 * MS
        self.assertTrue(delivery.summarize(*args)["gfx_window_shorter"])


if __name__ == "__main__":
    unittest.main()
