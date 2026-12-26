"""Offline checks for detection of stale targets and unstable probes."""
from pathlib import Path
import tempfile
import unittest

import clock_probe as probe


class ClockProbeTest(unittest.TestCase):
    def test_pool_excludes_discontinuities(self):
        periods = [0]*len(probe.versus.MHZ)
        periods[probe.versus.MHZ.index(282)] = 20_000
        blocks = []
        for origin in (10, 9_000_000_000):
            frames = [(origin, 0, origin-1), (origin+33_333_333, 0, origin+21_333_333)]
            blocks.append((frames, (0, [0]*len(periods)), (0.04, periods)))
        row = probe.pooled(blocks)
        self.assertEqual(row['n'], 2)
        self.assertEqual(row['over_49_9_ms'], 0)
        self.assertEqual(row['ready_to_show_ms'], 12)
        self.assertEqual(row['gpu_pct'], 50)
        self.assertEqual(row['gpu_mhz'], 282)
        self.assertAlmostEqual(row['gpu_mcycles_per_display'], 5.64)
        self.assertEqual(row['active_282_pct'], 100)
        self.assertEqual(row['active_222_pct'], 0)
        # A much shorter fragment on a lower step gets proportionally less weight.
        mixed = periods.copy()
        mixed[probe.versus.MHZ.index(282)] = 0
        mixed[probe.versus.MHZ.index(222)] = 5_000
        blocks[1] = (frames, (0, [0]*len(mixed)), (0.04, mixed))
        row = probe.pooled(blocks)
        self.assertEqual(row['active_222_pct'], 20)
        self.assertEqual(row['active_282_pct'], 80)
        self.assertEqual(row['gpu_mhz'], 270)

    def test_exact_step_is_not_a_valid_epoch(self):
        step = 33_333_333
        t = 20_000_000_000
        # The request is perfectly periodic but anchored at zero.
        times = [(t, step, t-12_000_000),
                 (t+29_166_667, 2*step, t+step-12_000_000),
                 (t+2*step, 3*step, t+2*step-12_000_000)]
        meta = probe.describe(times)
        self.assertEqual(meta['stale_targets'], 2)
        self.assertIsNone(meta['request_to_show_ms'])
        self.assertEqual(meta['desired_step_33333333'], 2)
        self.assertEqual(meta['shown_side'], 2)
        self.assertEqual(meta['ready_side'], 0)
        self.assertEqual(meta['ready_target_pct'], 100)
        changed = [(shown, shown-2_000_000, ready) for shown, _, ready in times]
        self.assertEqual(probe.describe(changed)['request_to_show_ms'], 2)
        self.assertEqual(probe.describe(changed)['desired_step_33333333'], 0)

    def test_state_proof(self):
        changes = [(0, 10), (2, 20)]
        probe.check_state(changes, 0, 10, 19)
        probe.check_state(changes, 2, 21, 40)
        for args in [(0, 5, 9), (0, 11, 20), (1, 21, 40)]:
            with self.assertRaises(ValueError):
                probe.check_state(changes, *args)

    def test_native_clock_log_and_invalid_history(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            (path/'run.log').write_text('info: FoldClock id=90 m=0 now=800 host=820 '
                'local=12 out=12 ref=21/0 last=87/710/0 domain=1 monotonic=1\n')
            self.assertEqual(probe.clock_samples(path),
                             [(90, 0, 800, 820, 12, 12, 21, 0, 87, 710, 0, 1)])
            (path/'raw').mkdir()
            (path/'raw'/'switches').write_text('0 100\n1 90\n')
            with self.assertRaises(ValueError):
                probe.switches(path)


if __name__ == '__main__':
    unittest.main()
