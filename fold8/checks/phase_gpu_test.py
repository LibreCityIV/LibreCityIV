"""Private-input GPU runs are optional. Exercise their oracles and readback guards here."""
import math
import struct
import unittest

import phase_gpu as gpu


class GPUChecks(unittest.TestCase):
    def test_endpoints_and_lerp_order(self):
        def calc(mode, w):
            return gpu.expected(mode, (4,0), ((gpu.RED, gpu.GREEN), w, 1, (1, 1)))

        self.assertEqual(calc("ps", 0), calc("ps", 1))
        self.assertEqual(calc("gray", .25), (.25, .25, .25, 1))
        for mode in ("blend", "straight"):
            self.assertEqual(calc(mode, -1), gpu.RED)
            self.assertEqual(calc(mode, 2), gpu.GREEN)
            self.assertEqual(calc(mode, .25), (.75, .25, 0, 1))

    def test_alpha_weighting_and_depth(self):
        case = ((gpu.RED, gpu.HIDDEN), .5, .5, (1, 1))
        self.assertEqual(gpu.expected("blend", (4,0), case), (.5,0,.5,.5))
        self.assertEqual(gpu.expected("straight", (4,0), case), (1,0,0,.5))
        self.assertEqual(gpu.expected("straight", (1,0), case), (1,0,0,.125))
        self.assertEqual(gpu.expected("straight", (4,1), case), (.5,0,0,.375))
        clear = ((gpu.CLEAR, gpu.HIDDEN), .5, 1, (1, 1))
        self.assertEqual(gpu.composite(gpu.expected("straight", (4,0), clear)), (*gpu.BG, 0))

    def test_independent_packed_readback(self):
        cases = [((gpu.RED, gpu.RED), .5, 0, (1, 1))]
        self.assertEqual(len(gpu.payload(cases)), 52)
        raw = struct.pack("<4f", 1,0,0,0)
        data = raw*3 + bytes(16) + raw + bytes((*gpu.BG,0))*5
        self.assertEqual(gpu.verify("ps", data, cases)["max_float_error"], 0)
        for bad in (data[:-1], data + b"x", struct.pack("<f", math.nan) + data[4:],
                    bytes(16) + data[16:], data[:-1] + b"\x02"):
            with self.assertRaises(ValueError):
                gpu.verify("ps", bad, cases)


if __name__ == "__main__":
    unittest.main()
