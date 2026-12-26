"""Numerical controls for the toe target only. No game files or solver."""
import math
import unittest

import motion_lock as ml


def row(i, x=0, mode="toe"):
    return [i, i/60, mode, "ground", 0, 0, 0, 0, 0, 0, 1, x, 0, 0, -.2, 0, 0]


def planted():
    lock = ml.ToeLock()
    lock.target(row(0), eligible=True)
    lock.target(row(1, .02), eligible=True)
    return lock


class LockTest(unittest.TestCase):
    def test_independent_moving_deck_metrics(self):
        for steps in ml.STEPS.values():
            for slip, expected in ((0, 0), (.02, 0), (.05, .02)):
                before, after, d = ml.trial(steps, slip)
                self.assertAlmostEqual(before["drift_m"], slip, places=12)
                self.assertAlmostEqual(after["drift_m"], expected, places=12)
                self.assertAlmostEqual(after["path_m"], expected, places=12)
                self.assertLessEqual(max(d.values()), .03+1e-12)
                self.assertEqual((after["marker"], after["max_height_m"]), ("toe", 0))
                for t in (.5, .6, .7, 1):
                    u = (t-.5)/.05
                    self.assertAlmostEqual(d[t], min(slip, .03)*(1+u)*math.exp(-u), places=12)

    def test_no_release_step_no_overshoot(self):
        lock = planted()
        correction = []
        for i in range(1, 62):
            pose = row(i+1, .02+i/100, "air")
            target = lock.target(pose, eligible=True)
            correction.append(pose[11]-target[0])
        self.assertAlmostEqual(correction[0], .02)
        self.assertTrue(all(a >= b >= 0 for a, b in zip(correction, correction[1:])))
        self.assertLess(correction[-1], 1e-8)

    def test_replant_keeps_residual(self):
        lock = planted()
        lock.target(row(2, .02, "air"), eligible=True)
        target = lock.target(row(3, .15), eligible=True)
        self.assertAlmostEqual(target[0], .15-.02*(1+1/3)*math.exp(-1/3))
        self.assertEqual(lock.target(row(4, .16), eligible=True), target)

    def test_tilted_support_keeps_normal_and_input(self):
        first, second = row(0), row(1)
        for sample in (first, second):
            sample[7:11] = [math.sqrt(.5), 0, 0, math.sqrt(.5)]
        second[11:14] = [.03, -.01, .04]
        original = second.copy()
        lock = ml.ToeLock()
        lock.target(first, eligible=True)
        target = lock.target(second, eligible=True)
        # Plane XZ. The 3:4 tangent error reaches the radial limit. Y stays free.
        self.assertLess(math.dist(target, (.012, -.01, .016)), 1e-12)
        self.assertEqual(second, original)

    def test_reset_for_discontinuity_other_plant_or_disabled_state(self):
        for index, value in ((0, 4), (1, .2), (1, 0), (2, "heel"), (2, "both"),
                             (3, "new"), (3, ""), (10, 0), (7, math.nan), (None, None)):
            lock = planted()
            pose = row(2, .02)
            if index is not None:
                pose[index] = value
            with self.subTest(field=index, value=value):
                self.assertEqual(lock.target(pose, eligible=index is not None), pose[11:14])
                self.assertEqual(lock.target(row(3, .04, "air"), eligible=True), [.04, 0, 0])


if __name__ == "__main__":
    unittest.main()
