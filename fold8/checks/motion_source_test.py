"""Small movement tables without a game binary or a disassembler."""
import unittest

import motion_source as motion


class MotionTest(unittest.TestCase):
    def setUp(self):
        self.text = {i: name for i, name in enumerate(motion.STOPS)}
        self.text.update({200: "move_player", 201: "move_player"})
        self.calls = [(0x870244 + i, 0x86E1E0, [0]*5 + [0x1800, 65, 0x10c8, 0x10c9, 49+i])
                      for i in range(16)]

    def read(self):
        return motion.registration(self.calls, lambda r: self.text.get(r, "other"),
                                   lambda r: 0x1000 + (r-0x800)//4, 0x1000, 0xd90000)

    def test_group_lookup_and_rebase(self):
        result = self.read()
        self.assertEqual(result["table"], {"rva": "0x00000800", "va": "0x00D90800"})
        self.assertEqual(result["slots"]["RStop_L"], 2)
        self.assertEqual(result["sharing_calls"], 16)

    def test_no_inference_from_names_alone(self):
        self.text[50] = motion.STOPS[1]
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            self.read()
        del self.text[50]
        self.calls[0][2][-3] = 0x1000
        with self.assertRaisesRegex(ValueError, "registration"):
            self.read()
        self.calls.pop(0)
        with self.assertRaisesRegex(ValueError, "missing"):
            self.read()

    def test_both_model_columns_must_match(self):
        line = "player,_,_, MOVE_PLAYER,_,_,_,_,_,move_player"
        self.assertEqual(motion.models(["#", line, "CS_one" + line[6:]]), 1)
        for rows in ([line, line], [line[:-1]], ["CS_" + line]):
            with self.assertRaises(ValueError):
                motion.models(rows)


if __name__ == "__main__":
    unittest.main()
