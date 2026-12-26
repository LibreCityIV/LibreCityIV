"""Offline regression for continuous weather takes, no phone or game files."""
import unittest

import film_audit as audit
import iv_trial


def fixture(dry=False):
    lines = ["weather reflections=%d gusts=%d" % (dry, not dry), "event=ripple_start enabled=0",
             "getup_start enabled=0", f"after ms=1000 actors=0 dry={int(dry)}"]
    start, length = (10000, 14000) if dry else (3000, 6600)
    if dry:
        lines.append("dry_start ms=10000 wet=1")
    for i, stage in enumerate((7, 6) if dry else (6, 7)):
        lines.append(f"film_cut ms={start} stage={stage} dry={int(dry)} wet=1")
        for t in range(125, length, 125):
            if dry:
                body = f"ms={start+t} mission=0 wet=0 original=0"
                y = .25 * 2**(-t/5000) + .2 * 2**(-t/14000) if stage == 7 else 0
                lines.append(f"reflection {body} strength=.5 result={y}")
                lines.append(f"wetpass {body} resources=1 pc=01463580 result={stage%2}")
            else:
                x, y = audit.expected_rain(t, stage == 7)
                lines.append(f"fixed_rain ms={start+t} stage={stage} phase_ms={t} "
                             f"x=4.025018 y=8.502787 z=-25 out_x={x:.7g} out_y={y:.7g}")
        for j, t in enumerate((250, 3500, 11800) if dry else (250, 2500, 5700)):
            slot = i*3+j
            lines.append(f"film_frame ms={start+t} slot={slot} first={30+slot} wet={int(not dry)}")
        lines.append(f"film_end ms={start+length} wet={int(not dry)}")
        start += length + (8500 if dry else 1250)
    if dry:
        lines.append("dry_end ms=46500 wet=0 crossed=10100")
    return "\n".join("IvTrial : " + line for line in lines)


def verify(log, arm):
    return audit.phases(iv_trial.parse(log.splitlines()), arm, {"frame": 20, "game_ms": 1000}, 35)


class FilmAudit(unittest.TestCase):
    def test_pulse(self):
        src = fixture()
        off, on = verify(src, "gusts")
        self.assertEqual(off["peak_delta_xy"], 0)
        self.assertAlmostEqual(on["peak_delta_xy"], 4.25, delta=.02)
        self.assertEqual(on["anchors"][-1]["delta_xy"], 0)
        self.assertAlmostEqual(audit.expected_rain(2560, True)[0], 6.912065, places=5)
        for key in ("phase_ms=125", "out_x=4.025018", "z=-25", "stage=7", "slot=1", "first=30",
                    "film_end ms=9600", "ms=3250", "out_y=11.", "gusts=1"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify(src.replace(key, key+"9", 1), "gusts")

    def test_spatial_gust(self):
        rows = []
        for line in fixture().splitlines():
            if "fixed_rain" in line:
                t = int(line.split("phase_ms=")[1].split()[0])
                u = max(0, min((t-768)/1792, (4864-t)/2304)) if "stage=7" in line else 0
                gain = u*u*(3-2*u)
                space = 512 if gain else 0
                line = (line.split("out_x=")[0] + "out_x=4.025018 out_y=8.502787 " +
                        f"tech={4 if gain else 0} spacing={space} spacing_y={space} " +
                        f"power={22*gain} power_y={14*gain} power_z=0")
            rows.append(line)
        log = "\n".join(rows)
        off, on = verify(log, "gusts")
        self.assertEqual((off["peak_power"], on["peak_delta_xy"]), (0, 0))
        self.assertAlmostEqual(on["peak_power"], 22, delta=.1)
        for key in ("tech=4", "out_x=4.025018", "spacing_y=512", "power_z=0", "power_y=0"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify(log.replace(key, key+"9", 1), "gusts")

    def test_dry(self):
        src = fixture(True)
        on, off = verify(src, "drying")
        self.assertGreater(on["first_reflection"], on["last"])
        self.assertEqual(on["fitted_retained"], .8)
        self.assertEqual(off["last"], 0)
        for old, new in (("stage=7", "stage=6"), ("resources=1", "resources=0"), ("mission=0", "mission=1"),
                         ("wet=1", "wet=0"), ("crossed=10100", "crossed=9500"), ("strength=.5", "strength=.1"),
                         ("film_end ", "lost "), ("film_frame ", "lost "), ("dry_start ", "lost "),
                         ("ms=10750", "ms=10250"), ("result=0.36", "result=0.46")):
            with self.subTest(old=old), self.assertRaises(ValueError):
                verify(src.replace(old, new, 1), "drying")
        with self.assertRaises(ValueError):
            verify(src, "gusts")

    def test_frame_identity(self):
        folder = "/data/files/fold-traces/500"
        seq = ["film_cut", "film_frame", (9, "shot-0-0.p6"), "film_end"]
        lines = [f"[FoldTrace] start {folder}", "IvTrial : after", "IvTrial : film_cut",
                 "IvTrial : film_frame", f"Dumped frame #9 (2040x1540, fmt=21) to {folder}/shot-0-0.p6",
                 "IvTrial : film_end", "STOP_COMPLETE Stopped cleanly"]
        log = "\n".join("12-23 01:00:00.001 77 94 I " + row for row in lines)
        audit.verify_log(log.splitlines(), "500", [], seq)
        for old, new in (("77 94", "88 94"), ("frame #9", "frame #8"), ("shot-0-0", "shot-1-0"),
                         ("film_frame", "shot"), ("500/shot", "501/shot"), ("STOP_COMPLETE", "FAIL")):
            with self.subTest(old=old), self.assertRaises(ValueError):
                audit.verify_log(log.replace(old, new, 1).splitlines(), "500", [], seq)


if __name__ == "__main__":
    unittest.main()
