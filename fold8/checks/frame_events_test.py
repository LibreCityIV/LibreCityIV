"""Check the synthetic A3 v1 example independently of any recorder or report.

This is a proposed side stream. FoldProfiler CSV stays separate. One file
holds a session, its game period and events in capture order. Within a session
each kind numbers attempts from 1, including lost writes, across all windows.
Only identical repeats of (kind, seq) are duplicates. IDs are local to a
window generation. ts_ns and other times are integer ns in the named clock.
mono is Android monotonic time. No conversion for local:9 is available here.

* window starts a surface generation with the indicated foreground state.
* begin marks Present entry with render frame, input sample and simulation tick IDs.
* queue marks QueuePresentKHR entry. submit and present identify work and
  presentation separately. limiter is the effective limiter. For an explicitly
  linked FoldPresentClock::lastDecision copy version, frameId, domainId,
  sampleNs, targetNs and branch to clock_version, clock_frame, clock_domain,
  sample_ns, target_ns and branch (IDs in deadline_audit.py). The DXVK frame
  and clock sample are independent of frame and ts_ns. Zero is a real return.
  Leave unverified links null, including when deadline() was bypassed.
* feedback is a DXVK report with its raw stage and present ID.
* shown is offline SurfaceFlinger evidence. ts_ns is actual display time,
  token identifies the composition, set_buffers lists ordered BLAST numbers
  and latched is its sole latch. requested_ns and ready_ns are observed times.
  Supply present only with a verified queue-to-buffer link (as in deadline_trace).
  The expected queue_seq distinguishes reused frame and present IDs after restart.
  Null means unavailable. Neither adjacent IDs nor nearby times prove a link.
* stop bounds observation. An unfinished tail gives the last known stage
  and elapsed foreground time, without asserting a hang.
"""
import json
from pathlib import Path
import unittest


class FrameEventsTest(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).parent
        self.data = json.loads((root/"frame_events_v1.json").read_text())
        self.expected = json.loads((root/"frame_events_v1.expected.json").read_text())
        self.events = {}
        self.duplicates = []
        for event in self.data["events"]:
            key = event["kind"], event["seq"]
            if key in self.events:
                self.assertEqual(self.events[key], event)
                self.duplicates.append(dict(kind=key[0], seq=key[1]))
            self.events[key] = event

    def rows(self, kind):
        return [event for (name, _), event in self.events.items() if name == kind]

    def test_capture(self):
        self.assertEqual(self.data["version"], 1)
        self.assertEqual(self.data["period_ns"], 33_333_333)
        for key in ("version", "session"):
            self.assertEqual(self.data[key], self.expected[key])
        for event in self.rows("begin"):
            self.assertTrue({"frame", "input", "tick"} <= event.keys())
        for event in self.rows("queue"):
            self.assertTrue({"submit", "target_ns", "clock_version", "clock_frame", "clock_domain",
                             "sample_ns", "branch", "limiter"} <= event.keys())
        for event in self.rows("feedback"):
            self.assertIn("stage", event)
        last, missing = {}, []
        window = None
        for (kind, seq), event in self.events.items():
            if kind == "window":
                window = event["window"]
            self.assertEqual(event["window"], window)
            self.assertIs(type(event["ts_ns"]), int)
            self.assertGreater(seq, last.get(kind, 0))
            missing.extend(dict(kind=kind, seq=i) for i in range(last.get(kind, 0)+1, seq))
            last[kind] = seq
        self.assertEqual(missing, self.expected["missing"])
        self.assertEqual(self.duplicates, self.expected["duplicates"])

    def test_links_and_replacements(self):
        queues = {(q["window"], q["present"]): q for q in self.rows("queue")}
        self.assertEqual(len(queues), len(self.rows("queue")))
        starts = {(b["window"], b["frame"]): b for b in self.rows("begin")}
        for q in queues.values():
            start = starts[q["window"], q["frame"]]
            self.assertEqual(start["clock"], q["clock"])
            self.assertLessEqual(start["ts_ns"], q["ts_ns"])
        rejected = []
        for report in self.rows("feedback"):
            q = queues[report["window"], report["present"]]
            if report["clock"] != q["clock"]:
                rejected.append(dict(seq=report["seq"], reason="clock_mismatch"))
        self.assertEqual(rejected, self.expected["rejected_feedback"])
        displays, replaced = [], []
        for row in self.rows("shown"):
            window, token = row["window"], row["token"]
            buffers = row["set_buffers"]
            self.assertEqual(buffers, list(range(buffers[0], row["latched"]+1)))
            replaced.extend(dict(window=window, token=token, buffer=b) for b in buffers[:-1])
            frame = queue_seq = None
            if row["present"] is not None:
                q = queues[window, row["present"]]
                self.assertEqual(q["clock"], row["clock"])
                self.assertEqual(q["target_ns"], row["requested_ns"])
                self.assertLessEqual(q["ts_ns"], row["ts_ns"])
                frame, queue_seq = q["frame"], q["seq"]
            displays.append(dict(window=window, token=token, frame=frame, queue_seq=queue_seq))
        self.assertEqual(displays, self.expected["displays"])
        self.assertEqual(replaced, self.expected["replaced"])

    def test_display_gaps(self):
        shown = self.rows("shown")
        gaps = []
        for a, b in zip(shown, shown[1:]):
            if a["window"] != b["window"]:
                continue
            self.assertEqual(a["clock"], b["clock"])
            gap = {"window": b["window"], "from": a["token"], "to": b["token"],
                   "ns": b["ts_ns"]-a["ts_ns"]}
            self.assertGreater(gap["ns"], 49_900_000)
            if b["requested_ns"] is None:
                gap.update(case="unknown", reason="missing_request")
            else:
                slot = a["ts_ns"] + self.data["period_ns"]
                request, ready = b["requested_ns"]-slot, b["ready_ns"]-slot
                self.assertEqual((request, ready), (0, 1))
                cases = (("neither_late", "ready_only"), ("request_only", "both_late"))
                gap["case"] = cases[request > 0][ready > 0]
            gaps.append(gap)
        self.assertEqual(gaps, self.expected["gaps"])

    def test_unfinished_tail_after_restart(self):
        first, restart = self.rows("window")
        self.assertNotEqual(first["window"], restart["window"])
        self.assertTrue(restart["foreground"])
        begin, stop = self.data["events"][-2:]
        self.assertEqual((begin["kind"], stop["kind"]), ("begin", "stop"))
        self.assertEqual(begin["window"], restart["window"])
        self.assertNotIn((begin["window"], begin["frame"]),
                         {(q["window"], q["frame"]) for q in self.rows("queue")})
        self.assertEqual((begin["window"], begin["clock"]), (stop["window"], stop["clock"]))
        self.assertEqual(dict(window=begin["window"], frame=begin["frame"], last=begin["kind"],
                              observed_ns=stop["ts_ns"]-begin["ts_ns"]), self.expected["unfinished"])


if __name__ == "__main__":
    unittest.main()
