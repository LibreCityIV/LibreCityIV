"""Check portable RTTI totals without an APK, NDK, executable or profiles."""
import csv
import hashlib
import unittest

import engine_scope as scope


class ScopeTests(unittest.TestCase):
    def test_global_owners(self):
        def table(name, *targets):
            return dict(class_name=name, methods=[f"0x{i:08X}" for i in targets])

        tables = [table(".?AVCPed@a@@", 1, 1, 2), table(".?AVCPed@a@@", 1, 3),
                  table(".?AVCPed@b@@", 2, 4), table(".?AUOther@@", 3),
                  table(".?AVCPedExtra@@", 5), table(".?AVOther@CTaskNM@@", 6)]
        a = {"L_00000001", "L_00000002", "L_00000003"}
        b = {"L_00000004", "L_00000005"}
        rows = {k: values for k, *values in scope.report(tables, a, b, a | b)}
        self.assertEqual(rows["CPed$"], [2, 3, 4, 2, 1, 1, 2, 2])
        self.assertEqual(rows["CTask.*NM"], [0] * 8)

    def test_portable_report(self):
        with (scope.EVIDENCE / "engine-scope.csv").open() as stream:
            data = csv.reader(stream, strict=True)
            self.assertEqual(next(data), scope.FIELDS)
            rows = [(pattern, *map(int, counts)) for pattern, *counts in data]
        self.assertEqual([r[0] for r in rows], scope.PATTERNS)
        # Pin the static totals separately from measured on-device activity.
        static = "\n".join(",".join(map(str, r[:5])) for r in rows)
        self.assertEqual(hashlib.sha256(static.encode()).hexdigest(),
                         "cbc4853de307180996005ce18a0eccbfc8052f160f3ed6e97f98c2c4f59a53b0")
        for pattern, names, _, _, unique, a, b, merged, active in rows:
            with self.subTest(pattern=pattern):
                self.assertTrue(min(a, b) >= 0 and max(a, b) <= merged <= min(a+b, unique))
                self.assertTrue(int(bool(merged)) <= active <= min(names, merged))
        self.assertIn(("NmRsCBU", 18, 18, 88, 81, 8, 47, 47, 18), rows)
        self.assertIn(("CTask.*NM", 17, 17, 137, 100, 0, 16, 16, 3), rows)
        self.assertIn(("CTaskComplexCombat", 15, 15, 131, 108, 0, 0, 0, 0), rows)


if __name__ == "__main__":
    unittest.main()
