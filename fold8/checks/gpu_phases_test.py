"""Synthetic 64-bit D3D timestamps joined to real FoldBatch analysis code."""
import io
import unittest

import batch_perf
from batch_perf_test import Run, csv_text
import gpu_phases as phases


def recordings(run):
    rows = []
    for r in run.gpu():
        begin, end = r["begin_ticks"], r["end_ticks"]
        step = (end-begin)//4
        rows.append(dict(frame=r["frame"], rt_ticks=begin-19_200, begin_ticks=begin,
                         c1_ticks=begin+step, c2_ticks=begin+2*step, c3_ticks=begin+3*step,
                         end_ticks=end, backbuffer_ticks=end+38_400, present_ticks=end+57_600,
                         frequency_hz=r["frequency_hz"], disjoint=0, backbuffer=1, valid=1))
    return rows


def analyze(run, data, gpu=None):
    shadow = io.StringIO(csv_text(batch_perf.GPU_FIELDS, run.gpu() if gpu is None else gpu))
    times = io.StringIO(csv_text(phases.FIELDS, data))
    return phases.report(*run.sources(), shadow, times, *run.params)


class PhaseTest(unittest.TestCase):
    def test_exact_intervals_and_omitted_warmup(self):
        run = Run(150, 30, 2)
        out = analyze(run, reversed(recordings(run)[12:]), run.gpu()[12:])
        self.assertEqual(len(out), 10)
        self.assertEqual([r["enabled"] for r in out[:-2]], [0, 1, 1, 0]*2)
        for r in out:
            self.assertEqual(r["valid_total"], 1188)
            self.assertEqual(r["expected_total"], 1200)
            self.assertEqual(r["frames"], 480 if r["block"] == "all" else 120)
            self.assertEqual(r["before_shadows_ms"], 1)
            self.assertEqual(r["after_shadows_ms"], 3)
            self.assertEqual(r["to_backbuffer_ms"], 2)
            self.assertEqual(r["backbuffer_to_present_ms"], 1)
            self.assertEqual(r["c4_ms"], 2 if r["enabled"] else 2.5)
            self.assertEqual(r["shadows_p95_ms"], 8 if r["enabled"] else 10)
            self.assertEqual(r["rt_to_present_ms"], 12 if r["enabled"] else 14)

    def test_optional_backbuffer_does_not_change_denominator(self):
        run = Run()
        data = recordings(run)
        data[3].update(backbuffer=0, backbuffer_ticks=0)
        a, b = analyze(run, data)[-2:]
        self.assertEqual(a["backbuffer_frames"], a["frames"]-1)
        self.assertIsNone(a["to_backbuffer_ms"])
        self.assertIsNone(a["backbuffer_to_present_p95_ms"])
        self.assertEqual(a["after_shadows_ms"], 3)
        self.assertEqual(b["to_backbuffer_ms"], 2)

    def test_bad_rows_and_mismatched_clocks(self):
        run = Run()
        data = recordings(run)
        for edit in (dict(frame=data[5]["frame"]), dict(begin_ticks=1), dict(valid=0),
                     dict(valid=4), dict(c2_ticks=1), dict(c3_ticks=data[3]["c1_ticks"]),
                     dict(rt_ticks=2**64), dict(backbuffer=0), dict(backbuffer_ticks=1),
                     dict(present_ticks=data[3]["end_ticks"]-1), dict(disjoint=1)):
            changed = data.copy()
            changed[3] = dict(data[3], **edit)
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                analyze(run, changed)
        with self.assertRaisesRegex(ValueError, "coverage"):
            analyze(run, data[:-1])
        gpu = run.gpu()
        gpu[3]["frequency_hz"] *= 2
        gpu[3]["gpu_ns"] //= 2
        data[3]["frequency_hz"] *= 2
        with self.assertRaisesRegex(ValueError, "frequency"):
            analyze(run, data, gpu)
        run.batch[3]["errors"] = 1
        with self.assertRaisesRegex(ValueError, "FoldBatch"):
            analyze(run, data)


if __name__ == "__main__":
    unittest.main()
