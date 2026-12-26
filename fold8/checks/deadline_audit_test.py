"""Overlapping synthetic histories with a re-anchor and a discarded buffer."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import deadline_audit as audit

P = 33_333_333
T = 10**15


def fixture(root, margin=1_999_999):
    (root/"layer").write_text("SurfaceView[com.gta4recomp.fold8/com.gta4recomp.MainActivity]@7(BLAST)#1")
    (root/"sf.jsonl").write_text("\n".join(
        json.dumps(dict(i=i, phase="quiet" if i else "init")) for i in range(3)))
    s, q = T, T-10_000_000
    records = [(q, s, s-9_000_000)]
    for gap, advance, lag in [(P, P, 8_000_000), (50_000_000, P+19_000_000, 50_000_000-P+margin),
                              (P, P, 6_000_000), (P+10_000_000, P+10_000_000, 6_000_000),
                              (P, P, 6_000_000), (50_000_000, P+19_000_000, 50_000_000-P-1),
                              (P, P, 6_000_000)]:
        if advance == P+10_000_000:
            records.append((q+P, s+gap, 0))
        q += advance
        s += gap
        records.append((q, s, s-lag))
    for i, rows in enumerate((records[:1], records[:6], records[4:])):
        lines = ["16666667", *(" ".join(map(str, row)) for row in rows)]
        (root/f"layer{i:02}.txt").write_text("\n".join(lines))


class DeadlineTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        fixture(self.root)

    def test_strict_boundaries(self):
        for delta, kind in [(0, "repeat"), (1, "short"), (12_666_666, "short"),
                            (12_666_667, "other"), (P, "regular"), (52_333_332, "other"),
                            (52_333_333, "large")]:
            self.assertEqual(audit.step(delta), kind)
        with self.assertRaises(ValueError):
            audit.step(-1)

    def test_steps_and_phase_identity(self):
        data = audit.analyze(self.root)
        self.assertEqual(data["intervals"], 7)
        self.assertEqual(data["duration_ns"], 5*P+110_000_000)
        self.assertEqual(data["raw_step_counts"], dict(regular=5, large=2, short=1))
        self.assertEqual((data["replaced_rows"], data["replaced_regular_then_short"]), (1, 1))
        for kind in ("request_only_late", "both_late"):
            self.assertEqual(data[kind]["large_between_regular_without_replacements"], 1)
            self.assertEqual(data[kind]["exact_multiple_of_period"], 0)
        phase = data["phase_ns"]
        self.assertEqual(phase["raw_net"], 48_000_000-P)
        self.assertEqual(phase["replacement_correction"], P)
        self.assertEqual(phase["displayed_excess"], 110_000_000-2*P)

    def test_margin_and_overlap_cut(self):
        for margin, near, far in [(1_999_999, 1, 0), (2_000_000, 0, 0), (8_000_000, 0, 1)]:
            fixture(self.root, margin)
            path = self.root/"layer02.txt"
            lines = path.read_text().splitlines()
            path.write_text("\n".join([lines[0], *lines[2:]]))
            summary = audit.analyze(self.root)["request_only_late"]
            self.assertEqual((summary["margin_below_2ms"], summary["margin_at_least_8ms"]), (near, far))

    def test_bad_deadline_or_inconsistent_discarded_buffer(self):
        path = self.root/"layer02.txt"
        lines = path.read_text().splitlines()
        q, s, _ = map(int, lines[1].split())
        for invalid in [q+1, 0, s+1, s-1_000_000_000]:
            path.write_text("\n".join([lines[0], f"{invalid} {s} 0", *lines[2:]]))
            with self.assertRaises(ValueError):
                audit.analyze(self.root)

    def test_cli_has_no_names_or_absolute_times(self):
        cmd = [sys.executable, "-B", audit.__file__, self.root]
        text = subprocess.check_output(cmd, text=True)
        self.assertEqual(json.loads(text), [audit.analyze(self.root)])
        self.assertNotIn(self.root.name, text)
        self.assertNotIn(str(T), text)
        broken = subprocess.run(cmd+[self.root/"private"], capture_output=True, text=True)
        self.assertNotEqual(broken.returncode, 0)
        self.assertFalse(broken.stdout)
        self.assertNotIn(self.root.name, broken.stderr)

    def test_decisions_cli_is_separate_from_historical_steps(self):
        events = Path(__file__).with_name("frame_events_v1.json")
        cmd = [sys.executable, "-B", audit.__file__, "--decisions", events]
        result, = json.loads(subprocess.check_output(cmd))
        self.assertEqual(result, dict(clock_version=2, through_queue_seq=5, missing_queue=1,
                                      duplicate_queue=0, missing_decision=0, other_version=0,
                                      invalid_decision=0, covered=4, zero_targets=0,
                                      branch_counts=dict(seed=2, regular=1, early=1)))
        # A regular step is ambiguous at exactly 2 ms of lead.
        self.assertEqual(audit.step(P), "regular")
        self.assertEqual([audit.step(P+i) for i in (1_000_000, 2_000_000)], ["other", "other"])
        self.assertNotIn("branch_counts", audit.analyze(self.root))

    def test_decision_coverage_and_zero_results(self):
        row = dict(kind="queue", seq=1, clock_frame=3, clock_domain=1, clock_version=2,
                   sample_ns=T, target_ns=T+2_000_000, branch=4)
        rows = [row, row.copy(), dict(row, seq=2, branch="repeat", target_ns=0),
                dict(row, seq=4, branch=9, target_ns=0), dict(row, seq=5, clock_version=3),
                dict(row, seq=6, clock_domain=None), dict(kind="queue", seq=7),
                dict(row, seq=8, branch="feedback"), dict(row, seq=9, target_ns=0),
                dict(row, seq=10, branch=7), dict(row, seq=11, sample_ns=False)]
        result = audit.decisions(dict(version=1, session=1, events=rows))
        self.assertEqual(result, dict(clock_version=2, through_queue_seq=11, missing_queue=1,
                                      duplicate_queue=1, missing_decision=2, other_version=1,
                                      invalid_decision=4, covered=3, zero_targets=2,
                                      branch_counts=dict(late=1, repeat=1, reset_feedback=1)))
        for rows in ([], [dict(row, clock_version=1)], [dict(row, branch=None)],
                     [dict(row, branch="regular", target_ns=1)], [dict(row, branch="regular")],
                     [dict(row, branch="seed", target_ns=T+audit.P)]):
            report = audit.decisions(dict(version=1, session=1, events=rows))
            self.assertEqual((report["covered"], report["branch_counts"]), (0, {}))

    def test_invalid_decision_stream_is_rejected(self):
        row = dict(kind="queue", seq=2)
        for events in ([row, dict(row, target_ns=0)], [row, dict(row, seq=1)],
                       [dict(row, seq=0)], [dict(row, seq=True)], [{}]):
            with self.assertRaises(ValueError):
                audit.decisions(dict(version=1, session=1, events=events))
        with self.assertRaises(ValueError):
            audit.decisions(dict(version=2, session=1, events=[row]))


if __name__ == "__main__":
    unittest.main()
