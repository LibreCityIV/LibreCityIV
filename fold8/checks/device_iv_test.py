"""Offline checks for the phone-side owner and inventory gates."""
import unittest
from unittest import mock

import device_iv as iv


class DeviceIVTest(unittest.TestCase):
    def test_owner(self):
        for uid, paths in (("10045", "game/GTAIV.exe"), ("shell", "")):
            with self.subTest(uid=uid), self.assertRaises(ValueError):
                iv.check_owner(mock.Mock(side_effect=[uid, paths]), "game")
        iv.check_owner(mock.Mock(side_effect=["10045", ""]), "game")

    def test_all_hashes_required(self):
        rows = {"GTAIV.exe": [1, "a"], "pc/file": [1, "b"]}
        for output in ("a  ./GTAIV.exe", "a  ./GTAIV.exe\nx  ./pc/file",
                       "a  ./GTAIV.exe\nb  ./pc/file\nc  ./other"):
            with self.subTest(output=output), self.assertRaises(ValueError):
                iv.verify(mock.Mock(return_value=output), rows, "game")

    @mock.patch("device_iv.iv_files", return_value={"GTAIV.exe": [100, "a"]})
    def test_space_and_destination(self, _):
        for free in (0, 10000000):
            shell = mock.Mock(side_effect=["package:base.apk", f"disk 0 0 {free}", OSError("in use")])
            with self.assertRaises(ValueError if not free else OSError):
                iv.stage(shell, None, "/sdcard/Download/IV")
            self.assertFalse(any(" tar " in str(c) for c in shell.call_args_list))
