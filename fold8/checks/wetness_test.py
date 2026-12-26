"""Deterministic weather controls for the offline road experiment."""
import unittest

from wetness import Road, SCHEDULES, deviation, simulate


class WetnessTest(unittest.TestCase):
    def test_schedules(self):
        reference = list(simulate(SCHEDULES["30 Hz"]))
        self.assertEqual([r[0] for r in reference], [i / 2 for i in range(29)])
        for label, steps in SCHEDULES.items():
            with self.subTest(schedule=label):
                samples = list(simulate(steps))
                self.assertLess(deviation(reference, samples), 1e-12)
                self.assertTrue(all(0 <= v <= 1 for s in samples for v in s[2:]))
        with self.assertRaises(ValueError):
            deviation(reference, reference[:-1])

    def test_cover_pause_return_and_dry(self):
        values = {t: (wet, ripple) for t, _, wet, ripple in simulate(SCHEDULES["variable"])}
        self.assertEqual(values[1], (0, 0))
        self.assertGreater(values[2][1], 0.99)
        self.assertAlmostEqual(values[3][1], values[2][1] / 256)
        self.assertGreater(values[4][1], 0.99)
        self.assertEqual([values[t][0] for t in (2, 3, 4, 5)], [1] * 4)
        self.assertLess(values[5][1], 0.004)
        self.assertAlmostEqual(values[6][0], 0.84375)
        self.assertEqual(values[6], values[7])
        for t in (8, 8.5, 9, 10):
            self.assertAlmostEqual(values[t][0], 0.5)
        self.assertGreater(values[9][1], 0.24)
        self.assertAlmostEqual(values[14][0], 0)

    def test_weather_dip_hitch_and_pause(self):
        road = Road()
        road.advance(0.1, 0.8, rain_ahead=True)
        for _ in range(12):
            road.advance(0.25, 0, rain_ahead=True)
        self.assertEqual(road.wet, 0.8)
        road.advance(12, 0, rain_ahead=False)
        self.assertEqual(road.elapsed, 0.25)
        road.advance(4, 1, rain_ahead=True, paused=True)
        self.assertEqual((road.elapsed, road.wet), (0.25, 0.8))

    def test_invalid_input(self):
        for dt, rain in [(-1, 0), (float("inf"), 0), (1, -0.2), (1, 1.2), (1, float("nan"))]:
            with self.assertRaises(ValueError):
                Road().advance(dt, rain, rain_ahead=False)


if __name__ == "__main__":
    unittest.main()
