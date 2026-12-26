"""Use the four existing CPU Presents to check FrameTracer subset boundaries."""
import unittest

from delivery_test import BOOT, LAYER, MS, inputs
import sf_frames as sf


CLOCK = dict(clocks=2, min_ns=BOOT, max_ns=BOOT+1, drift=1, lost=0)
ROWS = [dict(layer_name=LAYER, f=f, name=k, ts=BOOT+ns)
        for f, t in enumerate([20, 53, 86, 119], 1)
        for k, ns in [(sf.QUEUE, t*MS+1), (sf.READY, (t+4)*MS), (sf.SHOWN, (t+10)*MS)]]


class FramesTest(unittest.TestCase):
    def test_long_display(self):
        for extra, expected in [(0, []), (1, [2])]:
            rows = [dict(r, ts=BOOT+79_900_000+extra) if r['f'] == 2 and r['name'] == sf.SHOWN
                    else r for r in ROWS]
            result = sf.summarize(CLOCK, rows, inputs()[0])
            self.assertEqual(result['stages'][sf.SHOWN]['long_frames'], expected)

    def test_subset(self):
        rows = [r for r in ROWS if r['f'] != 2 and not (r['f'] == 4 and r['name'] == sf.SHOWN)]
        times = [(30*MS, 0, 24*MS), (96*MS, 0, 90*MS+1)]
        result = sf.summarize(CLOCK, rows, inputs()[0], (LAYER, times))
        self.assertEqual(result['queue_in_present'], 3)
        self.assertEqual(result['history']['exact_pairs'], 1)
        self.assertEqual(result['history']['queue_as_ready'], 0)
        shown = result['stages'][sf.SHOWN]
        self.assertEqual(shown['missing'], [[2, 2], [4, 4]])
        self.assertEqual(shown['intervals'], 0)
        self.assertEqual(shown['long_frames'], [])

    def test_queue_is_not_an_acquire(self):
        times = [(30*MS, 0, 20*MS+1), (96*MS, 42*MS, 86*MS+1)]
        result = sf.summarize(CLOCK, ROWS, inputs()[0], (LAYER, times))['history']
        self.assertEqual(result['queue_as_ready'], 2)
        self.assertEqual(result['exact_pairs'], 0)
        self.assertEqual(result['queue_to_acquire_ms'], [3.999999]*3)
        self.assertEqual(result['acquire_split']['long_ready_late_request_by_slot'], 1)
        partial = [r for r in ROWS if r['f'] != 3 or r['name'] != sf.READY]
        result = sf.summarize(CLOCK, partial, inputs()[0], (LAYER, times))['history']
        self.assertEqual(result['observed_acquire'], 1)
        self.assertNotIn('acquire_split', result)

    def test_no_reassignment(self):
        for ts in (BOOT+20*MS, BOOT+53*MS+1):
            result = sf.summarize(CLOCK, [dict(ROWS[0], ts=ts), *ROWS[1:]], inputs()[0])
            self.assertEqual(result['unmatched_queue'], [1])
        for clock, rows in [(dict(CLOCK, lost=1), ROWS), (CLOCK, ROWS*2),
                            (CLOCK, [dict(ROWS[0], layer_name=LAYER+'1'), *ROWS[1:]])]:
            with self.assertRaises(ValueError):
                sf.summarize(clock, rows, inputs()[0])

    def test_async_queue_keeps_the_exact_display_only(self):
        times = [(30*MS, 0, 24*MS), (63*MS, 0, 56*MS)]
        for missing in (False, True):
            rows = [r for r in ROWS if r['f'] != 2 or r['name'] != sf.QUEUE]
            if not missing:
                rows.append(dict(ROWS[0], f=2, ts=BOOT+56*MS))
            result = sf.summarize(CLOCK, rows, inputs()[0], (LAYER, times))
            self.assertEqual(result['queue_in_present'], 3)
            self.assertEqual(result['unmatched_queue'], [] if missing else [2])
            h = result['history']
            self.assertEqual(h['without_present_match'], [2])
            self.assertEqual((h['exact_shown'], h['observed_acquire']), (2, 2))
            self.assertEqual(h['queue_as_ready'], int(not missing))
        with self.assertRaises(ValueError):
            sf.summarize(CLOCK, ROWS, inputs()[0], (LAYER, times*2))


if __name__ == '__main__':
    unittest.main()
