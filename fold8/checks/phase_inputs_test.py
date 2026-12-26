"""Synthetic traces, including stale, incomplete and unsupported particle samples."""
from pathlib import Path
import struct
import tempfile
import unittest

import frame_diff as fd
from frame_diff_test import pack, trace
import phase_inputs as phase
import phase_overlay


def floats(*args):
    return struct.unpack("<4I", struct.pack("<4f", *args))


def make_frame(samples=True, half=False):
    # Reuse the frame_diff fixture for all untouched state groups.
    state = {}
    for _, _, _, _, _, size, name, *args in fd.RECORD.iter_unpack(trace()):
        state.setdefault(name.rstrip(b"\0").decode(), tuple(args[:size]))
    state["state.vb0"] = (2, 324, 108, 1) + (0,) * 12
    state["state.shader"] = (3, 6728, 0x44f2aa5b, 0x8f93c185, 4, 948,
                             0x3d1378b0, 0x994dfbad, 5) + (0,) * 7
    events = [("frame.begin", (1,)), ("stage_span", (1, 2, 0, 324, 648, 4096)),
              ("stage_lock", (1, 2, 324, 648, 4096, 1, 1)), ("stage_unlock", (1, 2, 324, 648)),
              ("dev_draw_primitive", (1, 4, 0, 2))]
    for tag in fd.GROUPS[:8]:
        if tag == "state.shader" and samples:
            events.append(("phase.layout", (1, 2, 324, 6, 36, 3, 68, 16 if half else 3, 0, 2)))
            for i in range(6):
                weight = -0.5 if i == 0 else 0.75
                w = floats(0, 0, weight, 0)
                if half:
                    w = struct.unpack("<2I", struct.pack("<4e", 0, 0, weight, 0)) + (0, 0)
                events.append(("phase.v", (1, i) + floats(0, 0, 0.5, 0) + w + floats(i, 0, 0, 0)))
        events.append((tag, state[tag]))
    events.append(("frame.end", (1, 0)))
    return events


class PhaseInputsTests(unittest.TestCase):
    def read(self, packets):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "7.bin"
            file.write_bytes(b"".join(pack(i, *packet) for i, packet in enumerate(packets, 1)))
            return fd.read(file)

    def test_numeric_inputs(self):
        for half in (False, True):
            row, = phase.audit(self.read(make_frame(half=half)))
            self.assertEqual((row["weight_min"], row["weight_max"], row["outside"]), (-0.5, 0.75, 1))
            self.assertEqual((row["distinct_weights"], row["varying_triangles"]), (2, 1))
            self.assertEqual(row["different_uv"], 6)
            self.assertEqual(row["samples"][-1]["position"], (5, 0, 0))

    def test_no_inference_from_old_draws(self):
        events = self.read(make_frame(False))
        row, = phase.audit(events)
        self.assertEqual(row, dict(draw=1, eligible=True, status="no_samples", vertices=6))
        for changed in (events[1]._replace(hr=1), events[1]._replace(tid=2),
                        events[1]._replace(args=(1, 2, 0, 0, 648, 4096))):
            row, = phase.audit([events[0], changed, *events[2:]])
            self.assertFalse(row["eligible"])
        packets = make_frame(False)
        packets.insert(next(i for i, e in enumerate(packets) if e[0] == "state.shader"),
                       ("phase.miss", (1, 3)))
        row, = phase.audit(self.read(packets))
        self.assertEqual((row["status"], row["detail"]), ("miss", (3,)))
        packets[packets.index(("phase.miss", (1, 3)))] = ("phase.miss", (1, 0))
        with self.assertRaisesRegex(ValueError, "miss reason"):
            phase.audit(self.read(packets))

    def test_no_stale_or_partial_read(self):
        events = self.read(make_frame())
        for tag, idx, new in (("stage_lock", 5, 3), ("stage_unlock", 1, 5), ("state.vb0", 2, 100),
                              ("state.shader", 7, 0), ("phase.layout", 5, 44),
                              ("phase.layout", 4, 99), ("phase.v", 1, 3), ("phase.v", 0, 2),
                              ("phase.v", 8, 0x7fc00000)):
            mutated = events.copy()
            i = next(i for i, e in enumerate(events) if e.op == tag)
            args = list(events[i].args)
            args[idx] = new
            mutated[i] = events[i]._replace(args=tuple(args))
            with self.subTest(tag=tag, idx=idx), self.assertRaises(ValueError):
                phase.audit(mutated)
        i = next(i for i, e in enumerate(events) if e.op == "phase.v")
        with self.assertRaises(ValueError):
            phase.audit(events[:i] + events[i+1:])

    def test_overlay_requires_unique_source_sites(self):
        files = phase_overlay.sources(fd.BRIDGE.parents[1])
        self.assertEqual(files["dxvk_backend.cpp"].count("phase::stage("), 1)
        self.assertEqual(files["fold8_draw.h"].count("phase::finish("), 1)
        for text in ("", "aa"):
            with self.assertRaises(ValueError):
                phase_overlay.replace(text, "a", "b")


if __name__ == "__main__":
    unittest.main()
