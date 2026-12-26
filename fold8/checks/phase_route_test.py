"""Synthetic PS selection, partial application, wrong rule and control cases."""
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import Mock, patch

import frame_diff
from frame_diff_test import pack
import phase_inputs
import phase_route as route
import phase_rules as wp
from visual_shaders_test import frame, registers
import visual_shaders as sm


def pair(name="fog", program="fog"):
    return dict(candidates=[name], program=program)


def words(key):
    size, h = key
    return size, h & 0xffffffff, h >> 32


SLOTS = [*range(64, 76), 256+66]
SIGNATURES = {phase_inputs.PS: "original"}
EXHAUST = dict(name=wp.TARGET, values=(*range(12), 4))
CONTROL = dict(name="fog", values=(*range(1, 13), 1))


def compact(softness=4):
    raw = frame((1, *words(phase_inputs.VS)), (2, *words(phase_inputs.PS)))
    rows = []
    vectors = enumerate(((*EXHAUST["values"][:-1], softness), CONTROL["values"]), 1)
    for _, tid, number, _, hr, size, name, *args in frame_diff.RECORD.iter_unpack(raw):
        op = name.rstrip(b"\0").decode()
        if op == "state.shader":
            n, values = next(vectors)
            data = struct.unpack("<14I", struct.pack("<14f", *values, 0))
            rows.append(pack(len(rows)+1, "sprite.regs", (n, *data), number, tid))
        rows.append(pack(len(rows)+1, op, args[:size], number, tid, hr))
    return b"".join(rows)


class RouteTest(unittest.TestCase):
    def test_require_target_and_control_in_each_set(self):
        control = pair("ped_breath", "original")
        for changed in (True, False):
            target = pair(program="fog" if changed else "original")
            self.assertTrue(route.evaluate([target, control], "fog", changed)["ok"])
            self.assertFalse(route.evaluate([target, control], "fog", not changed)["ok"])
            for rows in ([], [target], [control], [target, pair("ped_breath")],
                         [target, control, pair("other")], [target, control, dict(candidates=[])],
                         [target, control, dict(candidates=["fog", "other"])]):
                self.assertFalse(route.evaluate(rows, "fog", changed)["ok"])

    def test_registers_and_shader_binding(self):
        def read(ps):
            with tempfile.TemporaryDirectory() as work:
                src = Path(work) / "7.bin"
                src.write_bytes(frame((1, *words(phase_inputs.VS)), (2, *words(ps))))
                return frame_diff.read(src)

        trial = 123, 123456789012
        candidates = [dict(name="fog", values=(0,)*13)]
        signatures = {phase_inputs.PS: "original", trial: "fog"}
        regs = registers(1)+registers(2)
        events = read(trial)

        def run(ev, data):
            return list(route.observe(ev, data, SLOTS, candidates, signatures))

        self.assertEqual([r["program"] for r in run(events, regs)], ["fog", "fog"])
        self.assertEqual(run(read(phase_inputs.PS), regs)[1]["candidates"], ["fog"])
        hybrid = bytearray(regs)
        struct.pack_into("<f", hybrid, sm.REG_HEADER.size+16*(256+72), 1)
        for ev, raw in ((events, regs[:-1]), (events, registers(2)+registers(1)),
                        (events, hybrid), (read((1, 0x1234)), regs)):
            with self.assertRaises(ValueError):
                run(ev, raw)

    def test_exhaust_selection_compact_and_full(self):
        source = patch.multiple(wp, load=Mock(return_value=(None, None)), registers=Mock(return_value=SLOTS),
                                rules=Mock(return_value=[EXHAUST, CONTROL]), cross_check=Mock(return_value={}))
        with tempfile.TemporaryDirectory() as work, source, patch.object(route, "programs", return_value=SIGNATURES):
            src = Path(work) / "7.bin"
            side = src.with_suffix(".regs")

            def read():
                return route.collect_draws(None, [src], None, wp.TARGET)

            for value in (4, 1, 2):
                src.write_bytes(compact(value))
                rows = read()
                self.assertEqual([r["program"] for r in rows], ["original"]*2)
                for trial in (False, True):
                    self.assertEqual(route.evaluate(rows, wp.TARGET, trial)["ok"], value == (1 if trial else 4))
                if value == 1:
                    self.assertFalse(route.evaluate([dict(rows[0], program="fog"), rows[1]], wp.TARGET, True)["ok"])
                    self.assertFalse(route.evaluate([*rows, dict(rows[0], gSoftness=4)], wp.TARGET, True)["ok"])
                side.write_bytes(b"")
                with self.assertRaisesRegex(ValueError, "register count"):
                    read()
                data = registers(1) + registers(2)
                for n, vec in enumerate(((*EXHAUST["values"][:-1], value), CONTROL["values"])):
                    for slot, x in zip(SLOTS, vec):
                        struct.pack_into("<f", data, n*sm.REG_BYTES+sm.REG_HEADER.size+16*slot, x)
                side.write_bytes(data)
                self.assertEqual(rows, read())
                side.unlink()

    def test_compact_requires_one_valid_record_per_matching_draw(self):
        with tempfile.TemporaryDirectory() as work:
            src = Path(work) / "7.bin"
            src.write_bytes(compact())
            events = frame_diff.read(src)
        i = next(i for i, e in enumerate(events) if e.op == "sprite.regs")
        e = events[i]
        for change in (dict(tid=e.tid+1), dict(hr=1), dict(seq=e.seq-1), dict(seq=e.seq+1),
                       dict(args=e.args[:-1]), dict(args=(0, *e.args[1:])), dict(args=(2, *e.args[1:])),
                       dict(args=(*e.args[:-1], 0x3f800000)), dict(args=(1, 0x7fc00000, *e.args[2:]))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                list(route.observe(events[:i]+[e._replace(**change)]+events[i+1:],
                                   None, SLOTS, [EXHAUST, CONTROL], SIGNATURES))
        for altered in (events[:i]+events[i+1:], events[:i]+[e]+events[i:]):
            with self.assertRaises(ValueError):
                list(route.observe(altered, None, SLOTS, [EXHAUST, CONTROL], SIGNATURES))
        shader = events[i+1]
        events[i+1] = shader._replace(args=(0,)*8 + shader.args[8:])
        with self.assertRaisesRegex(ValueError, "unmatched"):
            list(route.observe(events, None, SLOTS, [EXHAUST, CONTROL], SIGNATURES))

    def test_exhaust_probe_rejects_shared_signatures(self):
        for soft in (1, 4):
            other = dict(name="other", values=(*EXHAUST["values"][:-1], soft))
            with self.assertRaisesRegex(ValueError, "core"):
                route.exhaust_rules(None, [EXHAUST, other])
        older = {"entity": {"min_different_of_8": {"original": 4, "trial": 0}}}
        with patch.object(wp, "cross_check", return_value=older), self.assertRaisesRegex(ValueError, "type 27"):
            route.exhaust_rules(None, [EXHAUST, CONTROL])


if __name__ == "__main__":
    unittest.main()
