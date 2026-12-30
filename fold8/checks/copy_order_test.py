"""Synthetic order checks only. The device evidence stays outside Git."""
import csv
from pathlib import Path
import tempfile
import unittest

import copy_order as copy


def event(op, key=0, tex=0, frame=2, tid=1):
    return dict(frame=frame, ns=frame*100, op="copy." + op, a=tid << 16 | key, b=tex)


def alloc(frame=1):
    return [event("alloc", frame=frame), event("target", tex=9, frame=frame)]


def write(frame=2):
    return [event("write", 10, 9, frame), event("written", 10, 9, frame)]


def read(key, frame=2):
    return [event("sprite.bind", key, 9, frame), event("bound", key, 9, frame),
            event("sprite.draw", 4, 9, frame)]


def scene(bank=0):
    key = bank << 8 | 7
    return [*alloc(), event("front", key, 9, 1, tid=2), event("queue", bank),
            event("scene"), *write(), *read(key), event("end", bank)]


class OrderTest(unittest.TestCase):
    def test_request_survives_present(self):
        for bank in (0, 1):
            events = scene(bank)
            for row in events:
                row["frame"] += 1302
            result = copy.analyze(events)
            hit, = result["sprite_witnesses"]
            self.assertEqual((hit["request_frame"], hit["write_frame"], hit["draw_frame"]),
                             (1303, 1304, 1304))
            self.assertTrue(hit["pending_at_write"])
            self.assertEqual(hit["request_to_draw_ns"], 100)

    def test_read_later_without_scene_and_with_overwrite(self):
        for bank in (0, 1):
            key = bank << 8 | 3
            for replace in (False, True):
                events = [*alloc(), event("queue", 1-bank), *write(), event("end", 1-bank),
                          event("front", key, 9, 3, 2), event("queue", bank, frame=3)]
                if replace:
                    events.extend(write(3))
                events.extend([*read(key, 3), event("end", bank, frame=3)])
                hit, = copy.analyze(events)["sprite_witnesses"]
                self.assertEqual(hit["write_frame"], 3 if replace else 2)
                self.assertEqual(hit["write_queue"], 2 if replace else 1)
                self.assertEqual(hit["pending_at_write"], replace)
                self.assertEqual(hit["request_to_write_start_ns"], 0 if replace else -100)

    def test_no_demand_proof_on_unknowns(self):
        s = scene()
        for events in (
            s[:2] + s[3:7] + s[-1:],               # withheld
            s[:3] + alloc(2) + s[3:],              # reused texture address
            s[:3] + [event("sprite", 7, 9)] + s[3:],
            s[:3] + [event("queue"), event("end")] + s[3:],
            s[:7] + read(8) + s[-1:],              # wrong slot
            s[:7] + read(263) + s[-1:],            # wrong bank
            s[:9] + [event("sprite.draw", 4, 10)] + s[-1:],
            s[:9] + [event("sprite.draw", 3, 9)] + s[-1:],
            s[:9] + [event("sprite.draw", 4, 9, tid=2)] + s[-1:],
            s[:2] + s[3:],                          # draw without a front request
        ):
            result = copy.analyze(events)
            self.assertEqual(result["sprite_witnesses"], [])
            self.assertEqual(result["unobserved_demand"], "unknown")

    def test_reject_ambiguous_pairs(self):
        s = scene()
        for events in (s[:-1], s[:6] + s[7:], s[:8] + s[9:],
                       s[:7] + [event("camera.bind", 0, 9)] + s[7:],
                       s[:7] + [event("bound", 7, 9)] + s[7:],
                       s[:9] + [event("unconfirmed", 4, 9)] + s[-1:],
                       s[:2] + s[3:7] + [s[2]] + s[7:],
                       s[:-1] + [event("front", 7, 9)] + read(7) + s[-1:],
                       s[:4] + [event("queue")] + s[4:],
                       s[:8] + [event("bound", 7, 8)] + s[9:],
                       s[:8] + [event("bound", 7, 9, tid=2)] + s[9:],
                       s[:7] + [event("front", 200, 9)] + s[7:],
                       s[:7] + [event("front", 32768, 9)] + s[7:],
                       s[:7] + [event("surprise")] + s[7:]):
            with self.subTest(events=events), self.assertRaises(ValueError):
                copy.analyze(events)

    def test_tied_times_counts_and_unfinished_tail(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            events = scene(1)
            events[-1]["frame"] = 3
            events[-1]["ns"] = 303
            frames = [(1, 150, 0, 3, 0, 0, 0), (2, 300, 1, 8, 0, 0, 0)]

            def replay(marks=events, history=frames):
                with (path / "frames.csv").open("w", newline="") as stream:
                    csv.writer(stream).writerows([copy.FRAMES.split(), *history])
                with (path / "actions.csv").open("w", newline="") as stream:
                    writer = csv.DictWriter(stream, copy.ACTIONS.split())
                    writer.writeheader()
                    writer.writerows(marks)
                return copy.analyze(copy.actions(path))

            extra = dict(frame=2, ns=200, op="input.other", a=0, b=0)
            marks = events[:-1] + [extra, events[-1]]
            result = replay(marks)
            self.assertEqual(result["counts"]["tail_boundaries"], 1)
            self.assertEqual(len(result["sprite_witnesses"]), 1)
            for bad in (events, marks + [event("sprite.draw", 4, 9, 3)],
                        marks[:-2] + [dict(extra, op=" copy.write"), marks[-1]],
                        marks + [dict(events[-1], ns=302)],
                        marks[:3] + [dict(marks[3], ns=149)] + marks[4:]):
                with self.assertRaises(ValueError):
                    replay(bad)
            with self.assertRaises(ValueError):
                replay(marks, [frames[0], (2, 300, 1, 8, 0, 0, 1)])


if __name__ == "__main__":
    unittest.main()
