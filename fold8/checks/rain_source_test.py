"""Synthetic CE argument events and VFS requests."""
import unittest

import rain_source as rain


class RainSourceTests(unittest.TestCase):
    def test_setup_sequence(self):
        events = []
        for i, name in enumerate(rain.NAMES):
            events.extend([("push", "xml"), ("push", name), ("call", 2 + i % 2)])
        events.extend([("push", ""), ("call", 1)])
        rain.sequence(events, [1, 2, 3])
        for i, bad in ((0, ("push", "dat")), (2, ("call", None)), (4, ("push", "other")),
                       (12, ("push", "common")), (13, ("call", 3))):
            with self.subTest(event=i), self.assertRaises(ValueError):
                rain.sequence(events[:i] + [bad] + events[i+1:], [1, 2, 3])
        with self.assertRaises(ValueError):
            rain.sequence(events[:3] + [("jne", None)] + events[3:], [1, 2, 3])

    def test_requests(self):
        logs = [f"[VFS] CreateFile('pc\\data\\effects\\{k}.xml', acc=0x80000000, disp=3) "
                f"-> 'test/files/game/pc/data/effects/{k}.xml'\n" for k in rain.NAMES]
        self.assertEqual(rain.requests(logs), [dict(line=i, layer="game") for i in range(1, 5)])
        first = logs[0].replace("/game/", "/gta4_writable/").replace(
            "/gtaRainEmitter.xml", "/gtarainemitter.xml")
        self.assertEqual(rain.requests(["other", first, *logs[1:]])[0],
                         dict(line=2, layer="gta4_writable"))
        for bad in (logs[1:], logs * 2, logs[::-1],
                    [logs[0].replace("/game/", "/unknown/"), *logs[1:]],
                    [logs[0].replace("pc\\data", "common\\data"), *logs[1:]],
                    [logs[0].replace("disp=3", "disp=4"), *logs[1:]]):
            with self.subTest(logs=bad), self.assertRaises(ValueError):
                rain.requests(bad)


if __name__ == "__main__":
    unittest.main()
