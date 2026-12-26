"""Synthetic rate1 transaction stream. No private APK, traces or hardware needed."""
import csv
import io
import json
from pathlib import Path
import tempfile
import unittest

import latch_phase as phase
import present

LAYER = "1234 SurfaceView[com.gta4recomp.fold8/com.gta4recomp.MainActivity]@0(BLAST)#42"
MS = phase.MS
BOOT = (1 << 56) + 71
PERIOD = 33_333_333


def fixture():
    profile = "# version=1\n" + ",".join(present.FIELDS) + "\n"
    clocks = [dict(ticks=2, lost=0, off=-BOOT, drift=52)]
    events, displays, times = [], [], []
    for n in range(1, 46):
        t = n*PERIOD
        profile += f"{n},8,sc,1,0,{t},{n},2,1,1,0,0,0,10,1,0,1\n"
        if n in (1, 45):
            continue
        for dt, label in [(1, "QueuePresentKHR"), (8, f"setBuffer {LAYER} - {n}"),
                          (9, f"latchBuffer {LAYER} - {n}"), (10, "NextFrameInterval 60_Hz")]:
            events.append(dict(ts=BOOT+t+dt*MS, dur=10, name=label, pid=1 if dt == 1 else 2))
        shown = t+17*MS+(4_166_667 if n%2 else 0)
        displays.append(dict(ts=BOOT+t+8*MS, shown=BOOT+shown+71,
                             jank="SurfaceFlinger Stuffing" if n%2 else "None"))
        times.append((shown, (n-1)*PERIOD, t+3*MS))
    return io.StringIO(profile+"# dropped=0\n# limited=0\n# end=1\n"), clocks, events, displays, times, LAYER


class LatchPhaseTest(unittest.TestCase):
    def test_matched_latches_do_not_imply_regular_display(self):
        result = phase.summarize(*fixture())
        self.assertEqual(result["matched"], 43)
        self.assertEqual(result["max_display_skew_ns"], 71)
        self.assertEqual(result["desired_equals_buffer_minus_one_times_33333333"], 43)
        self.assertEqual(result["intervals"]["latch"]["regular_1ms"], 42)
        self.assertEqual(result["intervals"]["shown"]["regular_1ms"], 0)
        self.assertEqual(result["side_after_regular_latch"], 42)
        self.assertEqual(result["side_with_delay_band_change"], 42)
        self.assertEqual(result["side_transitions"], {"none_to_stuffing": 21, "stuffing_to_none": 21})
        self.assertEqual(result["latch_to_show"]["under_10ms"]["median_ns"], 8*MS)

    def test_no_assumption_about_desired_or_jank(self):
        data = fixture()
        shown, _, ready = data[4][3]
        data[4][3] = (shown, ready, ready)
        data[3][3]["jank"] = "private label"
        result = phase.summarize(*data)
        self.assertEqual(result["desired_equals_buffer_minus_one_times_33333333"], 42)
        self.assertNotIn("private", json.dumps(result))
        self.assertNotIn(LAYER, json.dumps(result))

    def test_invalid_or_incomplete_match(self):
        for case in ("drift", "loss", "missing", "ambiguous", "expired", "layer",
                     "dropped", "gap", "unfinished", "wrong_buffer", "wrong_latch"):
            with self.subTest(case=case), self.assertRaises(ValueError):
                p, c, e, d, times, layer = fixture()
                if case == "drift":
                    c[0]["drift"] = phase.TOLERANCE+1
                elif case == "loss":
                    c[0]["lost"] = 1
                elif case == "missing":
                    d.pop(1)
                elif case == "ambiguous":
                    d.insert(2, dict(d[1], shown=d[1]["shown"]+1))
                elif case == "expired":
                    d[1]["shown"] += phase.TOLERANCE
                elif case == "layer":
                    layer += "8"
                elif case == "dropped":
                    d[2]["jank"] = "Dropped Frame"
                elif case == "gap":
                    times.pop(1)
                elif case == "unfinished":
                    e[0]["dur"] = -1
                elif case == "wrong_buffer":
                    e[6]["name"] = f"latchBuffer {LAYER} - 2"
                else:
                    d[1]["ts"] -= 3*MS
                phase.summarize(p, c, e, d, times, layer)

    def test_parsed_files_and_history(self):
        p, clocks, events, displays, times, _ = fixture()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "rate1"
            root.mkdir()
            (root / "fold-profiler-test.csv").write_text(p.getvalue())
            (root / "layer").write_text(LAYER)
            parsed = root / "trace.txt"
            with parsed.open("w") as stream:
                for rows in (clocks, events, displays):
                    writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
                    writer.writeheader()
                    writer.writerows(rows)
                    stream.write("\n")
            with (root / "sf.jsonl").open("w") as stream:
                for i in range(len(times)):
                    label = "init" if i == 0 else "active" if i in (15, 29) else "quiet"
                    print(json.dumps(dict(i=i, phase=label)), file=stream)
                    lines = ["16666664"] + [f"{q} {t} {r}" for t, q, r in times[max(0, i-1):i+1]]
                    (root / f"layer{i:02}.txt").write_text("\n".join(lines))
            self.assertEqual(phase.analyze(root, None, parsed), phase.summarize(*fixture()))
            last = root / "layer42.txt"
            original = last.read_text()
            for bad in [original.replace("16666664", "8333333"),
                        original.replace(str(times[41][2]), "8"),
                        original+"\n"+original.splitlines()[-1]]:
                last.write_text(bad)
                with self.assertRaises(ValueError):
                    phase.latency(root)


if __name__ == "__main__":
    unittest.main()
