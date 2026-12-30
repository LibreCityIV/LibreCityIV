"""Synthetic capped ABBA run with drift and deliberately slow warmups."""
import csv
import io
import unittest

import batch_perf
import present


def csv_text(keys, rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=keys)
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


class Run:
    def __init__(self, size=6, warmup=2, cycles=1, spikes=None):
        self.params = (size, warmup, cycles)
        self.batch = []
        self.profile = []
        self.footer = "# dropped=0\n# limited=0\n# end=1\n"
        self.header = "# version=1\n# dxvk_config=rate=30\n"
        wall, cpu = 1_000_000_000, 10_000_000
        # The batch signal is armed after three frames. The profile includes normal shutdown.
        for frame in range(1, 4*cycles*size+7):
            block, offset = divmod(frame-4, size)
            enabled = int(block % 4 in (1, 2))
            if 0 <= block < 4*cycles:
                self.batch.append(dict(frame=frame, block=block, enabled=enabled, hr=0,
                                       draws=200, focused=20*enabled, groups=8*enabled,
                                       saved_draws=12*enabled, errors=0, uploads=enabled))
            self.profile.append(dict(frame=frame, tid=31, path="sc", called=1, hr="0x00000000",
                                     start_ns=wall, cpu_ns=cpu,
                                     backend_ns=10_000_000+2_000_000*enabled,
                                     backend_cpu_ns=1_000_000, diag_ns=1_000_000,
                                     diag_cpu_ns=250_000, pause_before=0, pause_after=0,
                                     draws=200, states=400, hits=15, constants=32))
            # Inject a long interval into the first measured frame, never between measured starts.
            boundary = offset+1 == warmup or offset+1 == size
            wall += (spikes or {}).get(frame+1, 100_000_000 if boundary else 33_000_000)
            cpu += 13_000_000 - 2_000_000*enabled + 1000*frame

    def sources(self):
        batch = csv_text([*batch_perf.FIELDS, "uploads"], self.batch)
        profile = self.header + csv_text(present.FIELDS, self.profile) + self.footer
        return io.StringIO(batch), io.StringIO(profile)

    def gpu(self):
        size, warmup, _ = self.params
        rows = []
        for i, batch in enumerate(self.batch):
            begin = (1 << 60) + i*2_000_000
            ticks = 1_900_000 if i % size < warmup else 192_000 - batch["enabled"]*38_400
            rows.append(dict(frame=batch["frame"], begin_ticks=begin, end_ticks=begin+ticks,
                             frequency_hz=19_200_000, disjoint=0, gpu_ns=round(ticks/0.0192), valid=1))
        return rows

    def report(self, gpu=None):
        data = None if gpu is None else io.StringIO(csv_text(batch_perf.GPU_FIELDS, gpu))
        return batch_perf.report(*self.sources(), *self.params, gpu=data)


class BatchPerf(unittest.TestCase):
    def test_cpu_samples(self):
        run = Run(30, 5)
        counters = (*batch_perf.VALIDATION, *batch_perf.SAMPLED, *batch_perf.CACHE, *batch_perf.WINDOW)
        for i, row in enumerate(run.batch):
            row.update(dict.fromkeys(counters, 0))
            if i % 10 == 5:
                row.update(window_sample=1, cascades_cpu_ns=2000000 + row["enabled"]*100)
            if row["enabled"]:
                row.update(dict.fromkeys(batch_perf.VALIDATION, 1))
                row.update(cache_hits=3, cache_carried=5)
                if i % 10 == 0:
                    row.update(cpu_sample=1, cpu_reads=80, clock64_ns=6500, single=1,
                               admit_cpu_ns=100, sources_cpu_ns=200, pack_cpu_ns=300,
                               upload_cpu_ns=400, send_cpu_ns=500)

        run.batch[30]["send_cpu_ns"] = 9000  # Sampled during warm-up.
        run.batch[41].update(focused=88, saved_draws=80)  # Retained without a CPU sample.
        profile = run.header + csv_text(present.FIELDS, run.profile) + run.footer

        def result():
            return batch_perf.report(io.StringIO(csv_text(run.batch[0], run.batch)),
                                     io.StringIO(profile), *run.params)

        report = result()
        rows = list(csv.DictReader(io.StringIO(batch_perf.block_csv(report, "cpu"))))
        self.assertEqual([r["cpu_sample"] for r in rows], ["0", "2", "2", "0", "0", "4"])
        self.assertEqual(rows[-1]["sources_cpu_ns"], "800")
        self.assertEqual(rows[-1]["cache_hits"], "150")
        self.assertEqual([r["window_sample"] for r in rows], ["3", "3", "3", "3", "6", "6"])
        self.assertEqual(rows[-1]["cascades_cpu_ns_mean"], "2000100.0")
        self.assertEqual(report["paired_mean_deltas_ns"]["cascades_cpu_ns"]["median"], 100)
        cost = report["B"]["cpu_ns_per_saved_draw"]
        self.assertIsNone(report["A"]["cpu_ns_per_saved_draw"])
        self.assertEqual(cost["total"], 6000 / 48)
        for i, stage in enumerate(batch_perf.CPU_STAGES, 1):
            self.assertEqual(cost[stage], 400 * i / 48)
        with self.assertRaisesRegex(ValueError, "no retained FoldBatch CPU"):
            batch_perf.report(io.StringIO(csv_text(run.batch[0], run.batch)),
                              io.StringIO(profile), 30, 26, 1)
        for index, key, value in [(0, "cache_hits", 1), (31, "single", 1), (40, "cpu_sample", 0),
                                  (5, "window_sample", 0), (40, "window_sample", 1), (15, "cascades_cpu_ns", 0),
                                  (40, "clock64_ns", 0), (40, "cpu_reads", 39), (40, "single", 181),
                                  (40, "cache_carried", 6), (50, "send_cpu_ns", 10000000)]:
            row = run.batch[index]
            old, row[key] = row[key], value
            with self.assertRaisesRegex(ValueError, "FoldBatch CPU"):
                result()
            row[key] = old
        # Leave savings on the warm-up and unsampled frames only.
        for i in (40, 50, 70, 80):
            run.batch[i].update(focused=0, groups=0, saved_draws=0, cache_hits=0, cache_carried=0)
        self.assertIsNone(result()["B"]["cpu_ns_per_saved_draw"])
        for row in run.batch:
            del row["send_cpu_ns"]
        with self.assertRaisesRegex(ValueError, "incomplete FoldBatch CPU"):
            batch_perf.read_batch(io.StringIO(csv_text(run.batch[0], run.batch)), 30, 1)

    def test_validation_counters(self):
        run = Run()

        def extended(columns):
            for row in run.batch:
                row.update({k: row["enabled"] * (5000 if k == "pack_ns" else 4) for k in columns})
            data = csv_text([*batch_perf.FIELDS, "uploads", *columns], run.batch)
            profile = run.header + csv_text(present.FIELDS, run.profile) + run.footer
            return batch_perf.report(io.StringIO(data), io.StringIO(profile), *run.params)

        fields = batch_perf.VALIDATION
        with self.assertRaisesRegex(ValueError, "incomplete"):
            extended(fields[:-1])
        report = extended(fields)
        rows = list(csv.DictReader(io.StringIO(batch_perf.block_csv(report, "extended"))))
        self.assertEqual([r["shader_checks"] for r in rows], ["0", "16", "16", "0", "0", "32"])
        self.assertEqual(rows[-1]["pack_ns"], "40000")
        for index, key, value in [(0, "pack_ns", 1), (6, "stream_checks", 0), (6, "state_checks", 201)]:
            row = run.batch[index]
            old, row[key] = row[key], value
            data = csv_text([*batch_perf.FIELDS, "uploads", *fields], run.batch)
            with self.assertRaisesRegex(ValueError, "validation counters"):
                batch_perf.read_batch(io.StringIO(data), 6, 1)
            row[key] = old

    def test_public_blocks(self):
        run = Run(spikes={7: 55_000_000})
        for timed in (False, True):
            report = run.report(run.gpu() if timed else None)
            data = batch_perf.block_csv(report, "test1")
            rows = list(csv.DictReader(io.StringIO(data)))
            self.assertEqual([r["block"] for r in rows], ["0", "1", "2", "3", "all", "all"])
            self.assertEqual([r["enabled"] for r in rows], list("011001"))
            self.assertEqual(int(rows[-2]["gap_ns_p95"]), report["A"]["times"]["gap_ns"]["p95"])
            self.assertEqual(rows[-1]["gpu_ns_mean"], "8000000.0" if timed else "")
            self.assertNotIn("tid", rows[0])
            self.assertNotIn("start_ns", rows[0])
        with self.assertRaises(ValueError):
            batch_perf.block_csv(report, "/path")

    def test_gpu_reordered(self):
        run = Run(150, 30, 2)
        prior = run.report()
        self.assertNotIn("gpu", prior)
        result = run.report(reversed(run.gpu()))
        self.assertEqual(result["gpu"]["received"], 1200)
        self.assertEqual(result["gpu"]["measured"], 960)
        self.assertEqual(result["gpu"]["frequencies_hz"], [19_200_000])
        self.assertEqual(result["A"]["times"]["gpu_ns"]["count"], 480)
        self.assertEqual(result["B"]["times"]["gpu_ns"]["max"], 8_000_000)
        self.assertEqual(result["blocks"][0]["times"]["gpu_ns"]["count"], 120)
        self.assertEqual(result["B_minus_A"]["times"]["gpu_ns"]["mean_pct"], -20)
        self.assertEqual(result["paired_mean_deltas_ns"]["gpu_ns"]["lower_in_B"], 4)
        self.assertEqual(result["pairs_B_minus_A"][1]["times"]["gpu_ns"]["p95"], -2_000_000)
        for arm in ("A", "B"):
            result[arm]["times"].pop("gpu_ns")
            self.assertEqual(result[arm], prior[arm])

    def test_gpu_rounding_and_frequency(self):
        run = Run()
        rows = run.gpu()
        sample = rows[2]  # First measured frame, not the first start-to-start interval.
        sample.update(frequency_hz=2_000_000_000,
                      end_ticks=sample["begin_ticks"]+20_000_001, gpu_ns=10_000_001)
        report = run.report(rows)
        self.assertEqual(report["A"]["times"]["gpu_ns"]["max_frame"], sample["frame"])
        self.assertEqual(report["gpu"]["frequencies_hz"], [19_200_000, 2_000_000_000])
        sample["gpu_ns"] -= 1
        with self.assertRaisesRegex(ValueError, "conversion"):
            run.report(rows)

    def test_gpu_coverage(self):
        run = Run(150, 30, 2)
        rows = run.gpu()
        rows[10].update(disjoint=1, gpu_ns=0, valid=0)
        rows[11].update(frequency_hz=0, gpu_ns=0, valid=0)
        info = run.report(rows[10:])["gpu"]
        self.assertEqual((info["received"], info["valid"]), (1190, 1188))
        self.assertEqual(info["missing_frames"], list(range(4, 14)))
        self.assertEqual(info["invalid_frames"], [14, 15])
        self.assertEqual(info["disjoint_frames"], [14])
        rows[12].update(disjoint=1, gpu_ns=0, valid=0)
        with self.assertRaisesRegex(ValueError, "1190/1200, valid 1187"):
            run.report(rows[10:])
        rows = run.gpu()
        rows.pop(30)
        with self.assertRaisesRegex(ValueError, "1199/1200.*959/960"):
            run.report(rows)

    def test_gpu_reject_malformed(self):
        run = Run()
        for edit in (dict(frame=1000), dict(frame=6), dict(gpu_ns=0), dict(end_ticks=123),
                     dict(begin_ticks=-1), dict(begin_ticks=1 << 64), dict(frequency_hz=0),
                     dict(valid=2), dict(disjoint=2), dict(valid=0), dict(disjoint=1),
                     dict(gpu_ns=""), dict(gpu_ns="10.1")):
            rows = run.gpu()
            rows[3].update(edit)
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                run.report(rows)
        with self.assertRaisesRegex(ValueError, "0/24"):
            run.report([])
        with self.assertRaisesRegex(ValueError, "header"):
            batch_perf.report(*run.sources(), *run.params, gpu=io.StringIO("frame,gpu_ns\n"))

    def test_default_windows(self):
        run = Run(150, 30, 2)
        report = batch_perf.report(*run.sources())
        self.assertEqual((report["first"], report["last"]), (4, 1203))
        self.assertEqual((report["blocks"][0]["first"], report["blocks"][0]["last"]), (34, 153))
        self.assertEqual(len(report["blocks"]), 8)
        self.assertFalse(report["outliers"])
        for mode in ("A", "B"):
            self.assertEqual(report[mode]["frames"], 480)
            self.assertEqual(report[mode]["intervals"], 476)
            self.assertEqual(report[mode]["times"]["gap_ns"]["p95"], 33_000_000)
            self.assertEqual(report[mode]["totals"]["states"], 400*480)
        self.assertEqual(report["A"]["totals"]["saved_draws"], 0)
        self.assertEqual(report["B"]["totals"]["saved_draws"], 12*480)
        self.assertEqual(report["B"]["totals"]["uploads"], 480)
        self.assertEqual(report["B"]["saved_pct_of_draws"], 6)
        self.assertEqual(report["B"]["frames_with_savings"], 480)

    def test_paired_drift_and_cpu(self):
        report = Run().report()
        self.assertEqual([(p["A"], p["B"]) for p in report["pairs_B_minus_A"]], [(0, 1), (3, 2)])
        drift = report["paired_mean_deltas_ns"]["gap_cpu_ns"]
        self.assertEqual(drift, dict(lower_in_B=2, min=-2_006_000, max=-1_994_000, median=-2_000_000))
        delta = report["B_minus_A"]["times"]
        self.assertEqual(delta["gap_ns"]["mean"], 0)
        self.assertEqual(delta["outside_ns"]["mean"], -2_000_000)
        self.assertEqual(delta["backend_ns"]["p50"], 2_000_000)
        self.assertEqual(delta["outside_cpu_ns"]["mean"], -2_000_000)
        self.assertEqual(report["A"]["times"]["outside_ns"]["mean"], 22_000_000)
        self.assertEqual(report["A"]["times"]["outside_cpu_ns"]["mean"],
                         report["A"]["times"]["gap_cpu_ns"]["mean"]-1_250_000)

    def test_outliers_and_thresholds(self):
        run = Run(spikes={7: 50_000_000, 8: 66_666_000, 9: 2_000_000_001})
        run.profile[7]["backend_ns"] = 20_000_000
        report = run.report()
        self.assertEqual([o["end"] for o in report["outliers"]], [8, 9])
        self.assertEqual(report["outliers"][1]["outside_ns"], 1_979_000_001)
        self.assertEqual(report["A"]["times"]["backend_ns"]["max_frame"], 8)
        self.assertEqual(report["A"]["times"]["gap_ns"]["max_frame"], 9)
        self.assertEqual([report["A"][k] for k in ("over_50ms", "over_66666us", "over_2s")],
                         [2, 1, 1])

    def test_reject_batch(self):
        for edit in (dict(frame=11), dict(hr=1), dict(hr="0x0"), dict(errors=1), dict(enabled=0),
                     dict(block=0), dict(draws=199), dict(groups=11, saved_draws=9),
                     dict(groups=0, saved_draws=20), dict(saved_draws=11), dict(uploads=-1),
                     dict(focused=201, saved_draws=193)):
            run = Run()
            run.batch[6].update(edit)  # Reject errors even in the warmup.
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                run.report()
        for index in (0, 8, -1):
            run = Run()
            run.batch.pop(index)
            with self.subTest(index=index), self.assertRaises(ValueError):
                run.report()
        run = Run()
        run.batch[3].update(focused=2, groups=1, saved_draws=1)
        with self.assertRaises(ValueError):
            run.report()
        run = Run()
        for row in run.batch[8:12]:
            row.update(focused=0, groups=0, saved_draws=0)
        with self.assertRaises(ValueError):
            run.report()

    def test_reject_profile(self):
        for edit in (dict(frame=11), dict(hr="0x8876086c"), dict(called=0), dict(tid=22),
                     dict(path="dev"), dict(draws=199), dict(constants=""), dict(pause_after=1),
                     dict(pause_before=2, pause_after=2), dict(start_ns=1), dict(cpu_ns=1),
                     dict(backend_cpu_ns=22_000_000), dict(diag_ns=100_000_000)):
            run = Run()
            run.profile[6].update(edit)
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                run.report()
        for key in ("end=1", "limited=0", "dropped=0"):
            run = Run()
            run.footer = run.footer.replace(key, key[:-1]+"2")
            with self.subTest(key=key), self.assertRaises(ValueError):
                run.report()
        run = Run()
        run.profile.pop(1)
        with self.assertRaises(ValueError):
            run.report()
        run = Run()
        run.header += f"# pause={run.profile[10]['start_ns']},1\n"
        with self.assertRaises(ValueError):
            run.report()

    def test_invalid_parameters(self):
        for params in ((6, 5, 1), (6, -1, 1), (6, 1, 0), (6, 1, 2)):
            with self.subTest(params=params), self.assertRaises(ValueError):
                batch_perf.report(*Run().sources(), *params)


if __name__ == "__main__":
    unittest.main()
