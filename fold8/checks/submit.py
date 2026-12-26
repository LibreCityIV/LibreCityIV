"""Run the real FoldBatch submission state machine on the host."""
import argparse
import csv
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import batch_perf

HERE = Path(__file__).resolve().parent
BRIDGE = HERE.parents[1] / "runtime/d3d9_bridge"


def replay_commands(events, rows):
    """Reduce known CE road captures to setter order and per-draw validation inputs."""
    import frame_diff as fd
    draws = list(fd.draws(events))
    for row in rows:
        if row["phase"] not in ("c1", "c2", "c3", "c4"):
            continue
        start = row["first"] - 1
        group = draws[start:start + row["draws"]]
        first = group[0].call
        clear = next(e for e in reversed(events[:first.seq-1]) if e.op == "dev_clear")
        if clear.args[1] or clear.args[3:] != (2, 0, 0x3f800000, 7):
            raise ValueError("unexpected shadow clear")
        yield "begin"
        last = clear.seq
        for d in group:
            for e in events[last:d.call.seq-1]:
                if e.op.startswith(("state.", "stage_")):
                    continue
                if e.hr or e.tid != first.tid or (e.op.startswith("dev_") and e.args[0] != first.args[0]):
                    raise ValueError("failed or concurrent setter")
                if e.op == "dev_set_stream_source":
                    _, slot, vb, offset, stride, token = e.args
                    if slot or bool(vb) != bool(token):
                        raise ValueError("unresolved or extra stream")
                    yield f"{e.op} {int(bool(vb))} {offset} {stride}"
                else:
                    if e.op == "dev_set_indices" and not all(e.args):
                        raise ValueError("unresolved index binding")
                    yield e.op
            last = d.call.seq
            if d.call.op == "dev_draw_primitive":
                yield d.call.op
                continue
            a = d.call.args
            s = d.states
            sh, vb, z, t, vp = (s["state." + k].args for k in ("shader", "vb0", "depth", "test", "viewport"))
            if (d.call.op != "dev_draw_indexed_primitive" or a[1] != 4 or a[2] or a[3] or a[5]
                    or not (sh[8] and sh[9] and vb[0]) or vb[3] != 1 or any(vb[4::4]) or len(s) != 8):
                raise ValueError("unsupported replay draw")
            fields = (a[4], a[6], vb[1], vb[2], sh[1], sh[2] | sh[3] << 32, sh[5], sh[6] | sh[7] << 32,
                      *z[6:9], z[11], vp[11], t[8], vp[6], t[14], t[15], t[12], t[11])
            yield d.call.op + " " + " ".join(map(str, fields))
        yield "end"


def replay(exe, tmp, root):
    import scene_passes
    print("run,frame,indexed,admitted,vs_old,vs_new,ps_old,ps_new,decl_old,decl_new,"
          "freq_old,freq_new,extra_old,extra_new,state_old,state_new", flush=True)
    for r, events in scene_passes.reference_frames(root):
        if r["scene"] != "road":
            continue
        rows = scene_passes.analyze(events)
        commands = "\n".join(replay_commands(events, rows)) + "\n"
        result = subprocess.check_output([exe, "--replay"], cwd=tmp, input=commands, text=True)
        print(f"{r['run']},{r['frame']},{result.strip()}", flush=True)


def cpu_bench(exe, tmp):
    """Measure marker overhead on the same inputs, alternating execution order."""
    writer = csv.writer(sys.stdout, lineterminator="\n")
    fields = ("cpu_reads", "clock64_ns", "cascades_cpu_ns", *batch_perf.CPU_STAGES)
    writer.writerow(["run", "marker", "arm", "slot", "frames", "groups_per_frame", "frame_cpu_ns_mean",
                     *(k + "_mean" for k in fields)])
    for i, marker in enumerate((0, 1, 1, 0) * 2):
        run = tmp / f"bench-{i}"
        run.mkdir()
        if marker:
            (run / "fold-batch-cpu").touch()
        durations = subprocess.check_output([exe, "--bench-cpu"], cwd=run, text=True).splitlines()
        report, = run.glob("fold-perf-*.csv")
        with report.open() as stream:
            rows, _ = batch_perf.read_batch(stream, 150, 2)
        if len(durations) != len(rows):
            raise ValueError("incomplete CPU benchmark")
        buckets = {}
        for n, row in enumerate(rows):
            if n % 150 < 30:
                continue
            enabled = row["enabled"]
            slot = "detail" if enabled and n % 10 == 0 else "window" if n % 10 == 5 else "plain"
            row["frame_cpu_ns"] = int(durations[n])
            if (row["groups"] != 168*enabled or row["focused"] != 504*enabled
                    or row.get("cpu_sample", 0) != marker*(slot == "detail")
                    or row.get("window_sample", 0) != marker*(slot == "window")
                    or sum(row.get(k, 0) for k in fields[2:]) > row["frame_cpu_ns"]):
                raise ValueError("unexpected CPU workload or duration")
            buckets.setdefault(("AB"[enabled], slot), []).append(row)
        for (arm, slot), selected in buckets.items():
            writer.writerow([i, marker, arm, slot, len(selected), selected[0]["groups"],
                             *(round(sum(r.get(k, 0) for r in selected)/len(selected), 2)
                               for k in ("frame_cpu_ns", *fields))])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--bench", action="store_true", help="time the guard outside a shadow pass (-O3)")
    mode.add_argument("--bench-cpu", action="store_true", help="measure CPU sampling overhead on mock B frames (-O3)")
    mode.add_argument("--thread", action="store_true", help="check the mock with ThreadSanitizer")
    mode.add_argument("--frames", type=Path, help="replay shadow admission on the CE v1 reference directory")
    args = parser.parse_args()
    sanitizer = "thread" if args.thread else "address,undefined"
    flags = ["-O3"] if args.bench or args.bench_cpu else ["-O1", "-g", f"-fsanitize={sanitizer}",
                                         "-fno-sanitize-recover=all", "-fno-omit-frame-pointer"]
    with tempfile.TemporaryDirectory(prefix="fold8-submit-") as work:
        tmp = Path(work)
        exe = tmp / "submit"
        # Include the unchanged submitter beside the diagnostic stand-ins.
        shutil.copyfile(BRIDGE / "fold8_submit.h", tmp / "fold8_submit.h")
        (tmp / "fold8_shadow_check.h").touch()
        (tmp / "fold8_shadow_timer.h").touch()
        subprocess.run(["clang++", "-std=c++20", *flags, "-Wall", "-Wextra", "-Werror",
                        "-pthread", "-I", tmp, "-I", BRIDGE,
                        HERE / "submit_test.cpp", "-o", exe], cwd=tmp, check=True)
        if args.bench:
            subprocess.run([exe, "--bench"], cwd=tmp, check=True)
            return
        if args.bench_cpu:
            cpu_bench(exe, tmp)
            return
        if args.frames:
            replay(exe, tmp, args.frames)
            return
        for name in ("plain", "timed", "phases", "cpu"):
            run = tmp / name
            run.mkdir()
            check_run(exe, run, name in ("timed", "phases"), name == "phases", name == "cpu")
        # A skipped Android Present returns D3D_OK to CE even after four
        # good passes. The standalone shadow report must reject that frame.
        skipped = tmp / "skipped"
        skipped.mkdir()
        subprocess.run([exe, "--skip"], cwd=skipped, check=True)
        shadow, = skipped.glob("fold-shadow-*.csv")
        if "# incomplete frame=9 passes=4" not in shadow.read_text():
            raise SystemExit("Skipped Present accepted by FoldBatch check")
        report, = skipped.glob("fold-perf-*.csv")
        row, = csv.DictReader(report.read_text().splitlines())
        if (row["frame"], row["hr"], row["errors"]) != ("9", "0", "1"):
            raise SystemExit("Skipped Present missing from ABBA error count")


def check_run(exe, run, timed, phases, cpu):
    marker = run / "fold-timestamps"
    if timed:
        marker.touch()
    if phases:
        (run / "fold-phases").touch()
    if cpu:
        (run / "fold-batch-cpu").touch()
    subprocess.run([exe], cwd=run, check=True)
    report, = run.glob("fold-perf-*.csv")
    shadow, = run.glob("fold-shadow-*.csv")
    files = {report, shadow, run / "fold-gpu"}
    if cpu:
        files.add(run / "fold-batch-cpu")
    if timed:
        timings, = run.glob("fold-gpu-time-*.csv")
        files.update((marker, timings))
    if phases:
        extra, = run.glob("fold-gpu-phases-*.csv")
        files.update((run / "fold-phases", extra))
    if set(run.glob("fold-*")) != files:
        raise SystemExit("Unexpected FoldBatch files")
    if len(shadow.read_text().splitlines()) != 1:
        raise SystemExit("Unexpected incomplete frame in mock shadow pass")
    with report.open() as stream:
        rows, _ = batch_perf.read_batch(stream, 150, 2)
    if len(rows) != 1200:
        raise SystemExit(f"Unexpected ABBA frame count {len(rows)}")
    for n, row in enumerate(rows):
        active = int(n // 150 % 4 in (1, 2))
        expected = dict(frame=n + 9, block=n // 150, enabled=active, hr=0, draws=12,
                        focused=12*active, groups=4*active, saved_draws=8*active, errors=0,
                        shader_checks=4*active, stream_checks=4*active,
                        state_checks=4*active, layout_checks=4*active)
        if cpu:
            # Only enabled frames advance the cache. A preserves the last B.
            cold = n == 150
            sample = active and n % 10 == 0
            expected.update(cpu_sample=sample, cpu_reads=44*sample+2*cold,
                            cache_hits=3*active, cache_carried=active-cold, packed_bytes=384*cold,
                            single=0, **dict.fromkeys(batch_perf.REJECTED, 0))
        elif "cpu_sample" in row:
            raise SystemExit("Unexpected CPU data without marker")
        if not expected.items() <= row.items():
            raise SystemExit(f"Unexpected FoldBatch frame {n + 9} {row}")
        if not active and int(row["pack_ns"]):
            raise SystemExit("Pack time leaked into control")
    if not any(int(row["pack_ns"]) for row in rows):
        raise SystemExit("No pack measurements")
    if cpu and not sum(r[k] for r in rows for k in batch_perf.CPU_STAGES):
        raise SystemExit("Missing CPU measurements")


if __name__ == "__main__":
    main()
