"""Public synthetic checks. Optional arguments also replay private technical observations."""
import csv
from itertools import groupby
import math
from pathlib import Path
import sys
import tempfile
import unittest

from evidence import idle, verify
from pilot import HOME, Pilot, WAYPOINTS
from stage import FIELDS


def sample(path, expected):
    lines, reads = [], []
    for i in range(48):
        active = 11 <= i < 36
        phase = ("home" if i < 10 else "ready" if i == 10 else "in" if i < 24
                 else "out" if i <= 36 else "stop")
        ratio = max(0., min(1., (i-11)/25))
        pos = [a+(b-a)*ratio for a, b in zip(HOME, (898., -493., 15.3))]
        packet = i if active else 1 if i < 11 else 36
        y = 16000 if active else 0
        stamp = 10000+i*100
        outside = math.dist(HOME, (898., -493., 15.3))*max(0, min(i,35)-24)/25
        row = ["foot-"+phase, 100*i, i+1, 2000+i*100, *pos, 0, packet, 0, y, outside, expected, 0, stamp]
        lines.append(",".join(map(str,row)))
        reads.append(f"MacP1 {stamp} {packet} 0 {y} 0")
    (path/"fold-drive.csv").write_text("\n".join([FIELDS,*lines])+"\n")
    (path/"main.log").write_text("\n".join(reads)+"\n")
    (path/"fold-drive.result").write_text(f"OK MacFoot street 253={expected} 254=0 48\n")


class Foot(unittest.TestCase):
    def test_target_copy(self):
        from run import checksum, unchanged, validate
        from iv_save_test import fixture
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp).resolve()
            source = path/"source"
            copy = path/"SGTA411"
            data = fixture(missions=2)
            source.write_bytes(data)
            copy.write_bytes(data)
            pin = checksum(source)
            unchanged(path, source, copy, pin, 2)
            with self.assertRaises(ValueError):
                validate(source, pin, 1)
            with self.assertRaises(ValueError):
                validate(source, "wrong", 2)
            extra = path/"SGTA412"
            extra.write_bytes(data)
            with self.assertRaises(ValueError):
                unchanged(path, source, copy, pin, 2)
            extra.unlink()
            copy.unlink()
            copy.hardlink_to(source)
            with self.assertRaises(ValueError):
                unchanged(path, source, copy, pin, 2)
            copy.unlink()
            # Synthetic IV fixture stores 254 immediately after the passed count.
            data[0x110 + sum(9+i for i in range(13)) + 9 + 0x460] = 1
            copy.write_bytes(data)
            with self.assertRaises(ValueError):
                validate(copy, checksum(copy), 2)
            with self.assertRaises(ValueError):
                unchanged(path, source, copy, pin, 2)

    def test_receipt(self):
        for expected in [1,2]:
            with tempfile.TemporaryDirectory() as temp:
                path = Path(temp)
                sample(path, expected)
                self.assertEqual(verify(path, expected)["matched"],25)
                with self.assertRaises(ValueError):
                    verify(path, 3-expected)
                for name, old, new in [
                    ("main.log","MacP1",""),
                    ("main.log"," 16000 0"," 16000 1"),
                    ("main.log"," 36 0 0 0"," 36 0 8000 0"),
                    ("fold-drive.csv","foot-ready","foot-home"),
                    ("fold-drive.csv","foot-stop","foot-out"),
                    ("fold-drive.csv",",1100,",",1600,"),
                    ("fold-drive.csv",",0,12100",",1,12100"),
                    ("fold-drive.csv","15.3,0","19.3,0"),
                    ("fold-drive.result","48","47"),
                ]:
                    with self.subTest(name=name, old=old):
                        sample(path, expected)
                        f = path/name
                        self.assertIn(old, f.read_text())
                        f.write_text(f.read_text().replace(old,new))
                        with self.assertRaises(ValueError):
                            verify(path, expected)

    def test_neutral(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            rows = [FIELDS]
            log = []
            for t in range(0, 45000, 100):
                phase = "foot-home" if t < 1000 else "foot-ready"
                row = [phase,t,t+1,t+100,*HOME,0,1,0,0,0,1,0,t+500]
                rows.append(",".join(map(str,row)))
                log.append(f"MacP1 {t+500} 1 0 0 0")
            (path/"fold-drive.csv").write_text("\n".join(rows))
            (path/"fold-drive.result").write_text("FAIL foot-timeout\n")
            (path/"main.log").write_text("\n".join(log))
            self.assertEqual(idle(path,1)["drift_m"],0.)
            with self.assertRaises(ValueError):
                idle(path,2)
            log[44] = "MacP1 4900 1 32 0 0"
            (path/"main.log").write_text("\n".join(log))
            with self.assertRaises(ValueError):
                idle(path,1)

    def test_stop(self):
        pilot = Pilot()
        row = dict(ms=0, x=HOME[0], y=HOME[1], yaw=0, phase="foot-ready")
        pilot.step(row)
        for key, value in [("ms",9000), ("yaw",float("nan")), ("phase","unknown")]:
            with self.assertRaises(ValueError):
                pilot.step({**row, key:value})
        for i,(x,y,_) in enumerate(WAYPOINTS):
            row.update(ms=2000+i*500, x=x+HOME[0], y=y+HOME[1])
            axes = pilot.step(row)
        self.assertEqual(axes,(0.,0.))
        row.update(x=HOME[0], y=HOME[1])
        self.assertEqual(pilot.step(row),(0.,0.))

    def test_camera(self):
        for yaw in range(-180,181,15):
            pilot = Pilot()
            row = dict(ms=0, x=HOME[0], y=HOME[1], yaw=yaw, phase="foot-home")
            self.assertEqual(pilot.step(row),(0.,0.))
            row["phase"] = "foot-ready"
            x, y = pilot.step(row)
            a = math.radians(yaw)
            dx, dy = x*math.cos(a)+y*math.sin(a), x*math.sin(a)-y*math.cos(a)
            u, v, _ = WAYPOINTS[0]
            self.assertAlmostEqual(dx*v, dy*u)
            self.assertGreater(dx*u+dy*v,0)
            self.assertLessEqual(math.hypot(x,y),1)


def replay(file):
    seen = []
    with file.open() as stream:
        for take, rows in groupby(csv.DictReader(stream), lambda row:int(row["take"])):
            pilot = Pilot()
            for row in rows:
                x, y = [float(row["d"+axis+"_mm"])/1000 + HOME[i] for i,axis in enumerate("xy")]
                pilot.step(dict(ms=row["elapsed_ms"], x=x, y=y, yaw=0, phase="foot-in"))
                if pilot.i == len(WAYPOINTS):
                    break
            if pilot.i != len(WAYPOINTS):
                raise ValueError(f"missed waypoint {pilot.i} on take {take}")
            seen.append(take)
    if seen!=list(range(1,9)):
        raise ValueError("missing approaches")
    print("8/8 navigation paths crossed all waypoints")


if __name__ == "__main__":
    if len(sys.argv)>1:
        replay(Path(sys.argv.pop(1)))
    unittest.main()
