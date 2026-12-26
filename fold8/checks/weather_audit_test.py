"""Exercise the alternating weather log contract and immutable trace inventory."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import weather_audit as audit


def fixture(dry=False):
    rows = ["weather reflections=%d gusts=%d" % (dry, not dry), "event=ripple_start enabled=0",
            "getup_start enabled=0", "after ms=950 actors=0 dry=%d" % dry,
            "compare_start ms=1000 dry=%d survey=0" % dry]
    if dry:
        rows.append("dry_start ms=1000 wet=1")
    for i in range(6):
        on, t = i % 2, 1000 + i*2400
        rows.append(f"switch ms={t} stage={i} enabled={on}")
        rows.append(f"shot ms={t+1300} stage={i} enabled={on} first={30+i*10} count=3")
        for ms in range(t+1150, t+1700, 130):
            if dry:
                body = f"ms={ms} mission=0 wet=0 original=0"
                rows.append(f"wetpass {body} result={on} resources=1 pc=0146359B")
                rows.append(f"reflection {body} strength=0.5 result={on*.2}")
            else:
                xy = "out_x=6.508382 out_y=10.91948" if on else "out_x=4.025018 out_y=8.502787"
                rows.append(f"fixed_rain ms={ms} stage={i} phase_ms=214102 x=4.025018 y=8.502787 z=-25 {xy}")
    if dry:
        rows.append("dry_end ms=15400 wet=0 crossed=1100")
    rows.append("compare_end ms=15400 shots=6")
    return "\n".join("IvTrial : " + row for row in rows)


def verify(log, arm):
    return audit.verify_phases(audit.iv_trial.parse(log.splitlines()), arm,
                               {"game_ms": 950, "frame": 20}, list(range(100)))


class WeatherAudit(unittest.TestCase):
    def test_fixed_rain(self):
        src = fixture()
        self.assertEqual(len(verify(src, "gusts")), 6)
        for key in ["phase_ms=214102", "z=-25", "x=4.025018", "y=8.502787", "out_y=10.91948",
                    "first=40", "stage=4", "count=3", "enabled=1", "shots=6", "ms=2300"]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify(src.replace(key, key+"1", 1), "gusts")
        with self.assertRaises(ValueError):
            verify(src, "drying")

    def test_drying(self):
        src = fixture(True)
        self.assertEqual([x["reflection"] for x in verify(src, "drying")], [0, .2]*3)
        for old, new in [("wet=1", "wet=0"), ("resources=1", "resources=0"), ("mission=0", "mission=1"),
                         ("result=0.2", "result=0"), ("result=1 ", "result=0 "), ("crossed=1100", "crossed=5000"),
                         ("shot ms=", "missing ms="), ("switch ms=", "missing ms="), ("ms=2410", "ms=950")]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                verify(src.replace(old, new, 1), "drying")

    def test_bind_dump(self):
        folder = "/data/files/fold-traces/500"
        def dump(n, name):
            return f"Dumped frame #{n} (2040x1540, fmt=21) to {folder}/{name}"
        rows = [f"[FoldTrace] start {folder}", dump(1, "1.ppm.part"), "IvTrial : after",
                "IvTrial : compare_start", "IvTrial : switch", "IvTrial : shot",
                *[dump(i+4, f"shot-0-{i}.p6") for i in range(3)], "IvTrial : compare_end",
                "STOP_COMPLETE Stopped cleanly"]
        log = "\n".join("12-23 01:00:00.001 77 94 I " + row for row in rows)
        audit.verify_order(log.splitlines(), "500", [1], [4])
        for old, new in [("77 94", "88 94"), ("frame #5", "frame #4"), ("shot-0-1", "shot-1-0"),
                         ("switch", "shot"), ("500/shot", "501/shot"), ("STOP_COMPLETE", "FAIL")]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                audit.verify_order(log.replace(old, new, 1).splitlines(), "500", [1], [4])

    def test_device_receipt(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            trace = root/"trace"
            trace.mkdir()
            receipt = []
            names = ["frames.csv", "actions.csv"] + [f"shot-{i}-{j}.p6" for i in range(6) for j in range(3)]
            for name in names:
                (trace/name).write_bytes(name.encode())
                receipt.append(f"{hashlib.sha256(name.encode()).hexdigest()}  ./{name}")
            (root/"native.sha256").write_text("\n".join(receipt))
            with patch.object(audit.pilot, "check_image", return_value=(2040, 1540)), \
                    patch.object(audit.trace, "rows", return_value=[{"ns": 999}]):
                self.assertEqual(audit.verify_files(root, []), [999])
                (trace/"shot-1-2.p6").write_bytes((trace/"shot-0-2.p6").read_bytes())
                with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                    audit.verify_files(root, [])


if __name__ == "__main__":
    unittest.main()
