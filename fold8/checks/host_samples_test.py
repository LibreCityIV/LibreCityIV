"""Private-data-free checks of Fold8 simpleperf aggregation."""
from io import StringIO
import json
import unittest

import host_samples as hs


def sha(layout):
    return next(h for h, candidate in hs.LIBRARIES.items() if candidate == layout)


def sample(symbol, thread="GTA4_Main", library=hs.GAME, pc=2, tid=1, stamp=1, caller=None):
    text = (f"sample:\n  event_type: cpu-clock:u\n  time: {stamp}\n"
            f"  thread_id: {tid}\n  thread_name: {thread}\n  vaddr_in_file: {pc:x}\n"
            f"  file: /private/test/{library}\n  symbol: {symbol}\n")
    if caller:
        lib, va = caller
        text += (f"  callchain:\n    vaddr_in_file: {va:x}\n"
                 f"    file: /private/{lib}\n    symbol: private_function\n")
    return text


def frame(layout, *, lib=hs.DXVK, pc=None, caller_lib=hs.DXVK, adjust=2):
    return sample("private_symbol", "dxvk-frame", lib, layout.spin if pc is None else pc,
                  tid=2, stamp=11_000_000_001, caller=(caller_lib, layout.wait_call+adjust))


def report(*rows):
    return ("meta_info:\n  trace_offcpu: false\n  event_type: cpu-clock:u\n"
            "  app_package_name: com.gta4recomp.fold8\n" + "".join(rows)
            + f"lost_situation:\n  sample_count: {len(rows)}\n  lost_count: 0\n")


def analyze(text, layout=hs.OLD):
    return hs.analyze(StringIO(text), sha(layout))


class HostSamplesTest(unittest.TestCase):
    def test_self_counts_distinct_from_caller_and_no_private_text(self):
        leaf = "L_00F48750"
        text = report(sample(leaf), sample("L_01010101", "GTA4_Render"),
                      sample(leaf, "private_name", "lib_other.so"),
                      sample("gta4_native_private", "GTA4_W32_9999"),
                      sample("lookup_lifted_fn.llvm.123", "GTA4_W32_1234"),
                      sample("gta4_dispatch_ic_slow", caller=(hs.GAME, 99)),
                      sample("L_01010101_private"), frame(hs.OLD))
        r = analyze(text)
        self.assertEqual((r["span_s"], r["reviewed_leaf_count"]), (11, 12))
        self.assertEqual(r["sampled_leaves"], {leaf: 1})
        self.assertEqual(r["process"]["lifted_pct"], 25)
        self.assertEqual(r["process"]["leaves_pct"], 12.5)
        self.assertEqual(r["process"]["dispatch"], 2)
        self.assertEqual(r["process"]["native_prefix"], 1)
        self.assertEqual(r["threads"]["guest_workers"]["samples"], 2)
        self.assertEqual(r["threads"]["GTA4_Render"]["lifted_pct"], 100)
        self.assertEqual(sum(row["samples"] for row in r["threads"].values()), 8)
        self.assertNotIn("private", json.dumps(r))
        self.assertNotIn("9999", json.dumps(r))

    def test_dxvk_both_builds_and_library_boundaries(self):
        for layout in (hs.OLD, hs.NEW):
            with self.subTest(layout=layout.build):
                text = report(sample("L_01153270"),
                              frame(layout, adjust=0), frame(layout, adjust=4, lib="libc.so"),
                              frame(layout, pc=layout.clock_plt+12),
                              frame(layout, lib="[vdso]"), frame(layout, pc=layout.spin+48),
                              frame(layout, caller_lib="other.so"), frame(layout, adjust=8))
                dxvk = analyze(text, layout)["dxvk"]
                self.assertEqual(dxvk["frame_with_chain"], 7)
                self.assertEqual(dxvk["wait_chain"], 5)
                self.assertEqual(dxvk["spin_plt_libc_vdso_in_wait"], 4)
                self.assertEqual(dxvk["wait_process_pct"], 62.5)
                with self.assertRaises(ValueError):
                    analyze(text, hs.NEW if layout == hs.OLD else hs.OLD)
                with self.assertRaises(ValueError):
                    hs.analyze(StringIO(text), "unsupported")

    def test_coverage_and_completeness(self):
        row = sample("L_01153270")
        text = report(row, frame(hs.OLD))
        for bad in (text.replace("cpu-clock:u", "cycles:u"), text.replace("fold8", "other"),
                    text.replace("sample_count: 2", "sample_count: 1"),
                    text.replace("trace_offcpu: false", "trace_offcpu: true"),
                    text.replace("lost_count: 0", "lost_count: 1"),
                    text.replace("vaddr_in_file: 2", "vaddr_in_file: ?"),
                    text.replace("GTA4_Main", "other"), text.replace("L_01153270", "unknown"),
                    text.split("lost_situation:")[0], report(row, sample("L_01153270", tid=2),
                                                               frame(hs.OLD)),
                    report(row, sample("*libgta4recomp.so[+dead]"), frame(hs.OLD))):
            with self.assertRaises(ValueError):
                analyze(bad)


if __name__ == "__main__":
    unittest.main()
