"""Small deterministic tests without codecs, media, phone or game data."""
import struct
import unittest
from datetime import datetime, timedelta, timezone

from bench_movie import Clip, crossing, start_time, stamp


class TestClock(unittest.TestCase):
    def test_winscope(self):
        blob = struct.pack("<16sIqIQQ", b"#VV1NSC0PET1ME2#", 2, 1_000_000_000, 2, 2_000_000_000, 2_035_000_000)
        self.assertEqual(start_time(blob), (3, .035))
        for bad in [b"", blob[:-1], blob+b"0", b"!" + blob[1:], blob[:16]+b"0"+blob[17:],
                    blob[:-8]+blob[-16:-8]]:
            with self.assertRaises(ValueError):
                start_time(bad)

    def test_timestamp(self):
        zone = timezone(timedelta(hours=3))
        base = datetime(2026, 12, 31, 23, 59, 59, tzinfo=zone).timestamp()
        self.assertAlmostEqual(stamp(base, "01-01 00:00:00.500", zone), 1.5)
        self.assertAlmostEqual(stamp(base, "12-31 23:59:58.750", zone), -.25)

    def test_crossing(self):
        clip = Clip.__new__(Clip)
        clip.events = {"docks_walk":[(2., {"site":"21"})],
                       "docks_leg":[(8.5,{}),(15.,{}),(38.,{})],
                       "docks_end":[(21.5,{"site":"21"})],
                       "docks_actor":[(t,dict(site="21",along=x)) for t,x in
                                      [(2.8,-.4),(3.,.1),(10.,.15),(10.2,-.15),(16.,-.2),(17.,.2)]]}
        self.assertAlmostEqual(crossing(clip,21,0), 2.96)
        self.assertAlmostEqual(crossing(clip,21,1), 10.1)
        with self.assertRaises(ValueError):
            crossing(clip,21,2)


if __name__ == "__main__":
    unittest.main()
