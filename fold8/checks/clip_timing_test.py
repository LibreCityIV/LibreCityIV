"""Synthetic timestamps on the same monotonic clock, with no device inputs."""
from io import StringIO
import unittest

import clip_timing
import present


T = (1 << 56) + 71
LIB = "/lib/libgta4recomp.so"
MARK = "L_012E39E0"


def profile():
    s = "# version=1\n" + ",".join(present.FIELDS) + "\n"
    for i, dt in enumerate([0, 50_000_000, 110_000_000, 140_000_000, 205_000_000], 1):
        s += f"{i},8,sc,1,0,{T+dt},{dt},2,1,1,0,0,0,10,1,0,1\n"
    return s + "# dropped=0\n# limited=0\n# end=1\n"


def sample(dt, symbol="L_012E3860", caller=None, thread="GTA4_Main", tid=2, lib=LIB):
    row = (f"sample:\n  event_type: cpu-clock:u\n  time: {T+dt}\n  thread_id: {tid}\n"
           f"  thread_name: {thread}\n  file: {LIB}\n  symbol: {symbol}\n")
    if caller:
        row += f"  callchain:\n    file: {lib}\n    symbol: {caller}\n"
    return row


def samples(*rows):
    return ("meta_info:\n  trace_offcpu: false\n  event_type: cpu-clock:u\n"
            "  app_package_name: com.gta4recomp.fold8\n" + "".join(rows)
            + f"lost_situation:\n  sample_count: {len(rows)}\n  lost_count: 0\n")


def report(s, p=None):
    return clip_timing.report(StringIO(p or profile()), StringIO(s))


class ClipTimingTest(unittest.TestCase):
    def test_lab_requires_an_explicit_package_match(self):
        stock = samples(sample(0), sample(60_000_000, MARK), sample(150_000_000))
        lab = stock.replace("fold8", "fold8.lab3")
        r = clip_timing.report(StringIO(profile()), StringIO(lab), lab=True)
        self.assertEqual(r, report(stock))
        for data, use_lab in ((lab, False), (stock, True), (lab.replace(".lab3", ".lab2"), True)):
            with self.subTest(use_lab=use_lab), self.assertRaises(ValueError):
                clip_timing.report(StringIO(profile()), StringIO(data), lab=use_lab)

    def test_exact_half_open_boundaries_and_partial_frames(self):
        r = report(samples(sample(0), sample(109_999_999, caller=MARK),
                           sample(50_000_000, MARK), sample(110_000_000, MARK),
                           sample(204_999_999)))
        self.assertEqual((r["first"], r["last"], r["intervals"]), (1, 4, 3))
        self.assertEqual((r["over_50ms"], r["with_rollover"], r["over_50ms_with_rollover"]),
                         (1, 2, 1))
        self.assertEqual([(e["frame"], e["samples"], e["first_offset_ns"], e["last_offset_ns"])
                          for e in r["events"]], [(3, 2, 0, 59_999_999), (4, 1, 0, 0)])

    def test_unrelated_helpers_threads_and_libraries(self):
        r = report(samples(sample(1), sample(53_000_000, "L_012E32A0"),
                           sample(55_000_000, MARK, thread="render", tid=8),
                           sample(57_000_000, caller=MARK, lib="/lib/other.so"),
                           sample(205_000_000)))
        self.assertEqual((r["first"], r["over_50ms"], r["rollover_samples"]), (2, 2, 0))
        self.assertTrue(all(e["first_offset_ns"] is None for e in r["events"]))

    def test_reject_incomplete_or_ambiguous_measurements(self):
        good = samples(sample(0), sample(110_000_000))
        for bad in [good.replace("lost_count: 0", "lost_count: 1"),
                    good.replace("sample_count: 2", "sample_count: 3"),
                    good.replace("L_012E3860", "unknown"), good.replace("fold8", "other"),
                    good.split("lost_situation:")[0], samples(sample(0), sample(110_000_000, tid=3)),
                    samples(sample(1), sample(50_000_000))]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                report(bad)
        for bad in [profile().replace("dropped=0", "dropped=1"),
                    profile() + f"# pause={T+1},1\n", profile().replace("2,8,sc", "2,9,sc")]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                report(good, bad)


if __name__ == "__main__":
    unittest.main()
