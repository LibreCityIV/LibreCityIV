"""One exact Android package per comparison, even when both apps share a trace."""
from datetime import timezone
from pathlib import Path
import sqlite3
import tempfile
import unittest

import cadence
from cadence_test import LAYER
import deadline_runqueue
import deadline_trace
import delivery
import drive_pairs
import drive_series
from drive_series_test import capture, mock
import drive_three
import gpu_pairs
import sched_compare


LAB = LAYER.replace("fold8/", "fold8.lab/")


class PackageTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)

    def test_exact_application_and_activity(self):
        self.assertEqual(cadence.native_package(LAB), "com.gta4recomp.fold8.lab")
        for bad in (LAB.replace(".lab/", ".lab2/"), LAB.replace(".lab/", ".LAB/"),
                    LAB.replace(".MainActivity", ".lab.MainActivity"), LAB+"'", "X++ window#5"):
            with self.assertRaises(ValueError):
                deadline_trace.query_sql(bad)
        policy = "10 21 com.gta4recomp.fold8\n11 22 com.gta4recomp.fold8.lab"
        self.assertEqual(sched_compare.ids(policy, False, cadence.native_package(LAB)), ("11", "22"))
        self.assertEqual(sched_compare.ids(policy, False), ("10", "21"))

    def test_strict_and_diagnostic_pair(self):
        a, b = self.root/"a", self.root/"b"
        capture(a, False, 0)
        capture(b, False, 300)
        args = mock.OFFSETS, timezone.utc, (0, 250), 100
        (a/"layer").write_text(LAB)
        left = drive_series.load(a, *args)
        right = drive_series.load(b, *args)
        for diagnostic in (True, False):
            with self.assertRaisesRegex(ValueError, "packages differ"):
                drive_series.validate([left, right], diagnostic)
        with self.assertRaisesRegex(ValueError, "packages differ"):
            list(drive_pairs.analyze(a, b, mock.OFFSETS, timezone.utc, other_is_arm=True))
        with self.assertRaisesRegex(ValueError, "packages differ"):
            list(drive_three.analyze([a, b, self.root/"w"], mock.OFFSETS, timezone.utc))
        with self.assertRaisesRegex(ValueError, "packages differ"):
            list(gpu_pairs.analyze([a, b], [self.root/"w1", self.root/"w2"]))
        (b/"layer").write_text(LAB.replace("#42", "#62"))
        drive_series.validate([left, drive_series.load(b, *args)], False)

    def test_lab3_archive_only(self):
        lab3 = LAYER.replace("fold8/", "fold8.lab3/")
        package = cadence.PACKAGE + ".lab3"
        self.assertEqual(cadence.native_package(lab3), package)
        for suffix in (".lab2", ".lab30", ".lab3.debug", ".lab3x"):
            with self.assertRaises(ValueError):
                cadence.native_package(lab3.replace(".lab3", suffix))
        with self.assertRaises(ValueError):
            cadence.canonical_layer("RequestedLayerState{" + lab3 + " parentId=1}", package)
        a, b = self.root/"a", self.root/"b"
        args = mock.OFFSETS, timezone.utc, (0, 250), 100
        for root, offset in ((a, 0), (b, 300)):
            capture(root, False, offset)
            (root/"layer").write_text(lab3)
        cadence.same_package([a, b])
        left = drive_series.load(a, *args)
        drive_series.validate([left, drive_series.load(b, *args)], False)
        for other in (LAYER, LAB):
            (b/"layer").write_text(other)
            with self.assertRaisesRegex(ValueError, "packages differ"):
                cadence.same_package([a, b])
            with self.assertRaisesRegex(ValueError, "packages differ"):
                drive_series.validate([left, drive_series.load(b, *args)], True)

    def test_perfetto_filters_with_both_processes(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
            CREATE TABLE process(upid, pid, name);
            CREATE TABLE thread(upid, utid, tid, name);
            CREATE TABLE thread_track(id, utid);
            CREATE TABLE slice(ts, dur, track_id, name);
            CREATE TABLE thread_state(utid, ts, dur, state);
            INSERT INTO process VALUES(3, 3, '/system/bin/surfaceflinger');
            INSERT INTO thread VALUES(3, 3, 3, 'sf');
            INSERT INTO thread_track VALUES(3, 3);
        """)
        self.assertEqual(delivery.query_sql(self.root), delivery.SQL)
        for i, layer in enumerate((LAYER, LAB), 1):
            db.execute("INSERT INTO process VALUES(?,?,?)", (i, i, cadence.native_package(layer)))
            db.execute("INSERT INTO thread VALUES(?,?,?,'GTA4_Main')", (i, i, i))
            db.execute("INSERT INTO thread_track VALUES(?,?)", (i, i))
            db.execute("INSERT INTO thread_state VALUES(?,0,1,'Running')", (i,))
            db.execute("INSERT INTO slice VALUES(0,1,?,'QueuePresentKHR')", (i,))
            db.execute("INSERT INTO slice VALUES(1,1,3,?)", (f"setBuffer {layer} - 1",))
            db.execute("INSERT INTO slice VALUES(2,1,?,?)", (i, f"acquireNextBufferLocked - {layer} frame=1"))
            db.execute("INSERT INTO slice VALUES(3,1,3,?)", (f"voteType=Explicit {layer} fps=30 Hz",))
        for i, layer in enumerate((LAYER, LAB), 1):
            (self.root/"layer").write_text(layer)
            queries = deadline_trace.query_sql(layer, deadline_runqueue.SQL).split(";")
            self.assertEqual([r[2] for r in db.execute(queries[2])],
                             ["QueuePresentKHR", f"setBuffer {layer} - 1", f"acquireNextBufferLocked - {layer} frame=1"])
            self.assertEqual([r[0] for r in db.execute(queries[3])], [i])
            self.assertEqual([r[0] for r in db.execute(queries[4])], [i])
            events = list(db.execute(delivery.query_sql(self.root).split(";")[1]))
            self.assertEqual([(r[2], r[3]) for r in events],
                             [("QueuePresentKHR", i), (f"setBuffer {layer} - 1", 3),
                              (f"voteType=Explicit {layer} fps=30 Hz", 3)])


if __name__ == "__main__":
    unittest.main()
