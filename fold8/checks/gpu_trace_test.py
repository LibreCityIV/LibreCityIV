"""Small synthetic streams. The two clocks must never be treated as one."""
import io
import unittest

import gpu_trace
import gpu_train
import gpu_select
import gpu_post_check


STREAM = """+----- NS -----+
0000000123   +0: start_render_pass loadCPP=4, width=2040, height=1540, attachment_count=5
0000000355 +232: end_render_pass tiledRender=true, forceRenderModeReason=, drawCount=5
ELAPSED: 232 ns
"""
LOG = """I TU : TU_AUTOTUNE: Algorithm: PREFER_SYSMEM, Mod Flags: 0x0 ()
I Fold8Pass: v1 30 1230 420 30 1380 1740 0 2 2 1 1 1 1 0
"""


class PassTest(unittest.TestCase):
    def test_post_output(self):
        line = "I Fold8PostCheck: frame=1 pixels=3141600 diff=0 varied=3000000"
        self.assertEqual(gpu_post_check.pixels([line], [1])[0]["diff"], 0)
        for bad in ([line, line], [], [line.replace("diff=0", "diff=1")],
                    [line.replace("3000000", "0")], ["E Fold8PostCheck: unverified frame=1"]):
            with self.assertRaises(ValueError):
                gpu_post_check.pixels(bad, [1])

    def test_shader_marker(self):
        opts = "Fold8 GPU autotune=default trace=use\n"
        active = "Fold8Post: PS12 center=1 n=64 c79.w=3f800000 force=0"
        self.assertEqual(gpu_select.controls(opts+active, True), ("center", "use"))
        self.assertEqual(gpu_select.controls("game started", True), ("center", "default"))
        for log in (active, opts, opts+active+"\nFold8PostCheck: frame=1",
                    opts.replace("default", "bandwidth")+active, opts.replace("use", "both")):
            with self.assertRaises(ValueError):
                gpu_select.controls(log, True)

    def test_select(self):
        def case(mode, cost):
            return dict(mode=mode, start=38, skin_source="live", shader="cse", apk="a", rows=[
                dict(section=s, gpu_mcycles_per_display=cost, p99_ms=40, target_pct=96,
                     over_49_9_ms=0) for s in ("all", "first_half", "second_half")])
        a = case("default", 7)
        b = case("bandwidth", 6)
        self.assertEqual(gpu_select.select([a, b]), "bandwidth")
        for key, value in (("p99_ms", 41), ("over_49_9_ms", 1), ("target_pct", 95),
                           ("gpu_mcycles_per_display", 7)):
            c = case("profiled", 5)
            c["rows"][2][key] = value
            self.assertEqual(gpu_select.select([a, c]), "default")
        for c in [a, dict(b, start=41), dict(b, skin_source="skin"), dict(b, apk="b"), dict(b, shader="center")]:
            with self.assertRaises(ValueError):
                gpu_select.select([a, c])

    def test_driver(self):
        self.assertEqual(list(gpu_trace.passes(io.StringIO(STREAM))),
                         [(2040, 1540, 5, "gmem", 5, 232)])
        rows = list(gpu_trace.families(io.StringIO(STREAM)))
        self.assertEqual(rows[0]["draws"], 5)
        self.assertEqual(rows[0]["ns"], 232)
        for text in (STREAM+STREAM, STREAM.split("0000000355")[0], STREAM.replace("355", "123"),
                     STREAM.replace("0000000123", "bad")):
            with self.assertRaises(ValueError):
                list(gpu_trace.passes(io.StringIO(text)))

    def test_eligibility(self):
        algo, row = next(gpu_trace.batches(io.StringIO(LOG)))
        self.assertEqual(algo, "PREFER_SYSMEM")
        # Layout and maintenance failures can describe the same copy.
        self.assertEqual(row["eligible"], 1)
        for s in (LOG.split("\n", 1)[1], LOG.replace("420 30", "420 421"),
                  LOG.replace("2 2 1", "2 3 1"), LOG.replace("v1 30", "v1 31")):
            with self.assertRaises(ValueError):
                list(gpu_trace.batches(io.StringIO(s)))

    def test_sequence_and_boundaries(self):
        def op(size, attachments=1, mode="sysmem"):
            return (*size, attachments, mode, 1, 100000)

        end = op(gpu_train.SWAP)
        frame = [op((1024, 1024))]*4 + [op(gpu_train.FULL, 5, "gmem"),
                                       op(gpu_train.FULL, 2)]
        frame += [op(s) for s in gpu_train.STEPS] + [op(gpu_train.FULL, 2), end]
        rows = list(gpu_train.windows([end]+frame+frame+frame[:-1]))
        self.assertEqual(len(rows), 2)
        stats = gpu_train.summary(rows)
        self.assertEqual(stats["total_ms"], len(frame)/10)
        self.assertEqual(stats["mrt_ms"], 0.1)
        self.assertEqual(stats["post_ms"], 0.1)
        self.assertEqual(stats["gmem_pct"], round(100/len(frame), 3))
        self.assertIsNone(gpu_train.street(frame[1:]))
        self.assertIsNone(gpu_train.street(frame[:-4]+frame[-3:]))
        self.assertIsNone(gpu_train.street(frame[:-2]+[op(gpu_train.FULL), end]))


if __name__ == "__main__":
    unittest.main()
