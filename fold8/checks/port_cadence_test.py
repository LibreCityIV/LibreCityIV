"""Offline checks for attribution and outlier handling in port_cadence."""
import unittest

import port_cadence as p


class CadenceTest(unittest.TestCase):
    def setUp(self):
        self.rows = []
        ns = 0
        for frame in range(1, 122):
            us = {2: 50000, 3: 66666, 4: 66667, 120: 2100000, 121: 4300000}.get(frame, 33333)
            ns += 1000 * us
            self.rows.append(dict(frame=frame, ns=ns, draws=20, hr=0, events=0, inputs=0,
                                  dropped=0, capture="ok" if frame == 121 else "off"))

    def test_outliers(self):
        result = dict(zip(p.FIELDS, p.window(self.rows, 121, 20)))
        self.assertEqual((result["intervals"], result["p95_us"]), (119, 33333))
        self.assertEqual((result["max_end_frame"], result["max_us"]), (120, 2100000))
        self.assertEqual([result[k] for k in ("over_50ms", "over_66666us", "over_2s")], [3, 2, 1])
        self.assertEqual(result["capture_gap_us"], 4300000)

    def test_invalid_window(self):
        for key, value in (("capture", "partial"), ("frame", 42), ("hr", 1),
                           ("events", 1), ("dropped", 1), ("inputs", 1), ("ns", 1)):
            with self.subTest(key=key):
                rows = self.rows.copy()
                rows[10] = dict(rows[10], **{key: value})
                with self.assertRaises(ValueError):
                    p.window(rows, 121, 20)


if __name__ == "__main__":
    unittest.main()
