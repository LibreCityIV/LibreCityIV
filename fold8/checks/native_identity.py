"""Offline build and runtime evidence for native FoldDrive comparisons.

Read apk.publish records by both digests. The verified controller target binds
the record to the launch. A FoldStream comparison also requires a traced loader
wait in each session. Requested settings alone cannot establish execution.
"""
import csv
from datetime import datetime
from pathlib import Path
import re

import apk
import build_record as record
import cadence
import ce
import launch_stop
import native_inputs
import pgo
import present


class Rejected(ValueError):
    """Contradictory inputs or a known failure. Only use fixed public reasons."""


class Missing(ValueError):
    """Required observation unavailable."""


def check(ok, reason):
    if not ok:
        raise Rejected(reason)


def need(ok, reason):
    if not ok:
        raise Missing(reason)


def build(records, arm):
    """Validate a stock, non-training package and its nested manifests."""
    sha, key = arm["apk_sha256"], arm["record_sha256"]
    check(set(arm) == {"apk_sha256", "record_sha256", "stream_wait"} and record.is_digest(sha)
          and record.is_digest(key) and type(arm["stream_wait"]) is bool,
          "arm_identity")
    need((records/sha/(key+".json")).is_file(), "missing_build")
    data = record.read(records/sha/(key+".json"))
    check(record.identity(data) == key and data["apk_sha256"] == sha, "build_digest")
    inp, libs = data["inputs"], data["libraries"]
    tags = {(cadence.PACKAGE, "OFF"): "fold8-ce", (cadence.PACKAGE, "USE"): "fold8-ce-use",
            (cadence.LAB_PACKAGE, "OFF"): "fold8-ce-lab"}
    check(data["schema"] == 1 and inp["ce"] == ce.specification()
          and inp["android"]["abi"] == "arm64-v8a" and inp["mode"] in ("OFF", "USE")
          and all(inp[k] is False for k in ("diagnostic", "fixture", "legacy")) and not inp.get("pass953")
          and data["tag"] and data["tag"] == tags.get((data["package"], inp["mode"])), "package")
    check(re.fullmatch("[0-9a-f]{40}", inp["commit"]) and inp["toolchain"] and inp["runtime_thinlto"] is True
          and all(record.is_digest(x) for x in (inp["source_sha256"], data["certificate_sha256"],
                                                data["dex_sha256"], inp["archive_sha256"])), "build_inputs")
    deps = inp["dependencies"]
    record.validate(deps, native_inputs.SCHEMA, native_inputs.FIELDS)
    check(deps["variant"] == "game" and deps["builder"] == "android_deps"
          and deps["recipe"] and deps["tools"] and deps["inputs"]["includes_and_sources"], "dependencies")
    need(all(record.is_digest(deps["inputs"]["libraries"][k])
             for k in native_inputs.SHARED + native_inputs.STATIC), "missing_dependency")
    need({"libgta4recomp.so", "libc++_shared.so", "libmain_hook.so", "libhook_impl.so",
          "libgsl_alloc_hook.so", "libfile_redirect_hook.so"} <= libs.keys(), "missing_library")
    for name in native_inputs.SHARED:
        check(libs[Path(name).name]["input_sha256"] == deps["inputs"]["libraries"][name], "dependency_hash")
    check(inp["turnip_sha256"] == libs[apk.TURNIP_SO]["packaged_sha256"] ==
          libs[apk.TURNIP_SO]["input_sha256"] == apk.TURNIP_SHA256, "driver")
    check(libs["libgta4recomp.so"]["build_id"] and
          all(record.is_digest(lib[k]) for lib in libs.values() for k in ("input_sha256", "packaged_sha256")),
          "libraries")
    archive = dict(inp["archive"])
    manifest = archive.pop("manifest_sha256")
    check(archive.pop("legacy") is False and manifest == record.identity(archive), "archive_manifest")
    record.validate(archive, pgo.ARCHIVE, pgo.FIELDS[pgo.ARCHIVE])
    check(archive["sha256"] == inp["archive_sha256"] and archive["mode"] == inp["mode"]
          and archive["signature"] == inp["training_id"] == record.identity(archive["recipe"])
          and archive["pgo_flags"] == pgo.flags(inp["mode"]), "archive")
    if inp["mode"] == "USE":
        pgo.check_profile(archive["training"], inp["training_id"])
        check(archive["training"]["sha256"] == archive["profile_sha256"], "training_profile")
    else:
        check(archive["training"] is None and archive["profile_sha256"] is None, "unexpected_profile")
    return data


def fixed_inputs(data):
    """Exclude only PGO products and the linked game DSO. Keep every other input and output."""
    def without(d, keys):
        return {k: v for k, v in d.items() if k not in keys}

    inputs = data["inputs"]
    archive = without(inputs["archive"], {"mode", "training", "profile_sha256", "pgo_flags",
                                          "sha256", "record_sha256", "manifest_sha256"})
    return record.identity(dict(data, tag=None, apk_sha256=None,
                                inputs=dict(inputs, archive=archive, archive_sha256=None, mode=None),
                                libraries=without(data["libraries"], {"libgta4recomp.so"})))


def builds(records, arms, change):
    """Allow a single named factor and pin the level of each arm before comparing."""
    check((change, set(arms)) in (("none", {"A"}), ("stream_wait", {"A", "B"}), ("pgo", {"A", "B"})),
          "declared_change")
    info = {name: build(records, arm) for name, arm in arms.items()}
    if change == "stream_wait":
        check(info["A"] == info["B"] and arms["A"]["stream_wait"] != arms["B"]["stream_wait"],
              "expected_stream_switch")
    elif change == "pgo":
        a, b = info["A"], info["B"]
        check(arms["A"]["stream_wait"] == arms["B"]["stream_wait"]
              and a["inputs"]["mode"] != b["inputs"]["mode"] and fixed_inputs(a) == fixed_inputs(b),
              "expected_pgo_only")
        check(a["apk_sha256"] != b["apk_sha256"] and a["inputs"]["archive_sha256"] != b["inputs"]["archive_sha256"]
              and a["libraries"]["libgta4recomp.so"]["packaged_sha256"] !=
                  b["libraries"]["libgta4recomp.so"]["packaged_sha256"], "unchanged_pgo_product")
    return info


# stopServices writes the counters after guest return and before teardown completes.
STEPS = (("GTA4Fold8", "Verified GTAIV.exe SHA-256="), ("GTA4JNI", "Game thread started ("),
         ("GTA4JNI", "FoldStream enabled="), *launch_stop.STEPS[:4],
         ("GTA4JNI", "FoldStream enabled="), *launch_stop.STEPS[4:])
DXVK = ("Build:", "Enabling frame rate limiter", "Present mode:", "Buffer size:")
TELEM, RATE = "[FOLD8_TELEM]", "Fold8 display:"
SLEEP, WAKE = "Fold8 presenter absolute sleep active", "FoldStop wake enabled"
THREADTIME = re.compile(r"(\d\d-\d\d \d\d:\d\d:\d\d\.\d{3})\s+(\d+)\s+\d+\s+I\s+(\w+)\s*:\s*(.*)")
CLOCK_PAD = 2_000_000  # 1 ms timestamp resolution and up to 1 ms trace offset spread.


def launch(log, enabled, start, offset, zone):
    """Bind all consumed logcat evidence to one app process and one lifecycle."""
    check(not re.search(r"Fatal signal|FATAL EXCEPTION|WM_(?:CLOSE|QUIT) timeout|Disabling frame rate limiter"
                        r"|Fold8 presenter sleep failed", log),
          "launch_failure")
    ref = datetime.fromtimestamp(start, zone)
    markers = tuple(text for _, text in STEPS) + DXVK + (TELEM, RATE, SLEEP, WAKE)
    switches = set()
    pid = previous = None
    steps, telemetry, rates, dxvk = [], [], [], set()
    for line in log.splitlines():
        if not any(key in line for key in markers):
            continue
        row = THREADTIME.fullmatch(line)
        check(row, "log_format")
        date, process, tag, msg = row.groups()
        # Android host sampling can start before the verified launch.
        if msg.startswith(RATE) and len(steps) in (0, len(STEPS)):
            continue
        if pid is None:
            pid = process
        check(process == pid, "mixed_launch")
        year = ref.year + (ref.month == 12 and date.startswith("01-")) - (ref.month == 1 and date.startswith("12-"))
        stamp = datetime.strptime(f"{year}-{date}", "%Y-%m-%d %H:%M:%S.%f").replace(tzinfo=zone)
        ns = round(stamp.timestamp()*1000)*1_000_000-offset
        check(previous is None or ns >= previous, "log_time")
        previous = ns
        if msg.startswith(TELEM):
            # Both telemetry versions count CPU Present completions. Never
            # interpret FPS, pending_ns or stalls as display observations.
            frame = re.match(r"\[FOLD8_TELEM\] frame=(\d+)(?: |$)", msg)
            check(tag == "GTA4JNI" and frame and 3 <= len(steps) <= 7, "telemetry_source")
            telemetry.append((ns, int(frame[1])))
        elif msg.startswith(RATE):
            rate = re.fullmatch(r"Fold8 display: ([1-9]\d*) mHz", msg)
            check(tag == "GTA4JNI" and rate, "display_source")
            rates.append((ns, int(rate[1])))
        elif SLEEP in msg:
            check(tag == "GTA4Native" and re.fullmatch(r"info:\s+"+SLEEP, msg)
                  and len(steps) == 3 and ns <= round(start*1e9)-offset+CLOCK_PAD
                  and SLEEP not in switches, "presenter_activation")
            switches.add(SLEEP)
        elif WAKE in msg:
            check(tag == "GTA4JNI" and msg == WAKE and len(steps) == 4
                  and WAKE not in switches, "stop_activation")
            switches.add(WAKE)
        elif any(key in msg for key in DXVK):
            # Native DXVK INFO lines reach logcat via the asynchronous stderr pipe.
            check(tag == "GTA4Native" and len(steps) == 3, "dxvk_source")
            text = re.sub(r"^info:\s+(?:Presenter: )?", "", msg)
            key = next((k for k in DXVK if text.startswith(k)), None)
            check(key and msg.startswith("info:"), "dxvk_format")
            if ns <= round(start*1e9)-offset+CLOCK_PAD:
                dxvk.add(key)
        else:
            check(len(steps) < len(STEPS) and tag == STEPS[len(steps)][0]
                  and msg.startswith(STEPS[len(steps)][1]), "launch_order")
            steps.append((ns, msg))

    need(len(steps) == len(STEPS) and telemetry and dxvk == set(DXVK), "missing_runtime_evidence")
    check(steps[0][1] == launch_stop.VERIFIED and
          re.fullmatch(r"Game thread started \(.*ep=0, turnip=1\)", steps[1][1]), "episode_or_driver")
    setup = re.fullmatch(r"FoldStream enabled=(\d+) trace=(\d+) FoldADPF requested=(\d+) available=(\d+)", steps[2][1])
    check(setup and (setup[1], setup[3], setup[4]) == (str(int(enabled)), "0", "0"), "applied_flags")
    need(setup[2] == "1", "stream_trace")
    stats = re.fullmatch(r"FoldStream enabled=(\d+) waits=(\d+) timeouts=(\d+) failed=(\d+) skipped=(\d+) "
                         r"wait_ns=\d+ sleep_ns=\d+", steps[7][1])
    check(stats, "stream_format")
    flag, waits, timeouts, failed, skipped = map(int, stats.groups())
    check(flag == int(enabled) and not failed and skipped <= timeouts <= waits
          and (enabled or not skipped), "stream_counters")
    need(waits, "no_loader_wait")
    return pid, [ns for ns, _ in steps], telemetry, rates, tuple(sorted(switches))


def coverage(root, stamps, telemetry, drive_ns, stop_ns):
    """FoldDrive samples the D3D9 counter incremented just before fold_begin."""
    with (root/"fold-drive.csv").open() as stream:
        drive = list(csv.DictReader(stream))
    # arm_start estimates the drive origin by interpolation with <=150 ms
    # spread. Do not equate elapsed_ms to the start of that Present.
    pad = 150_000_000
    for row in drive:
        frame = int(row["frame"])
        need(1 <= frame <= len(stamps), "drive_frame_coverage")
        if row["phase"] in ("start", "drive", "done"):
            when = drive_ns + int(row["elapsed_ms"])*1_000_000
            following = stamps[frame] if frame < len(stamps) else stop_ns
            check(stamps[frame-1]-pad <= when <= following+pad and when <= stop_ns+pad, "drive_frame_time")
    # Sampling precedes sensor reads and logcat. Repeated counts and frame
    # zero during startup are valid. A counter cannot see a future Present.
    last = 0
    for ns, frame in telemetry:
        need(frame <= len(stamps), "telemetry_coverage")
        check(frame >= last and (not frame or stamps[frame-1] <= ns+CLOCK_PAD), "telemetry_frame")
        last = frame


def runtime(root, data, enabled, display, start, offset, zone):
    """Require one continuous Present path and coverage of the entire recorded drive."""
    log = (root/"run.log").read_text(errors="replace")
    pid, steps, telemetry, rates, switches = launch(log, enabled, start, offset, zone)
    profiles = list(root.glob("fold-profiler-*.csv"))
    need(profiles, "missing_profiler")
    check(len(profiles) == 1, "multiple_profiles")
    name = re.fullmatch(rf"fold-profiler-{pid}-(\d+)\.csv", profiles[0].name)
    check(name, "profiler_process")
    opened = int(name[1])
    with profiles[0].open() as stream:
        keys = [line.partition("=")[0] for line in stream if line.startswith("# ") and not line.startswith("# pause=")]
        check(len(keys) == len(set(keys)), "repeated_profiler_metadata")
        stream.seek(0)
        info = present.summarize(stream)
        stream.seek(0)
        stamps = []
        for row in csv.DictReader(present.rows(stream, {}, [])):
            check(row["pause_before"] == row["pause_after"] == "0", "pause_epoch")
            need(int(row["frame"]) == len(stamps)+1, "profiler_sequence")
            stamps.append(int(row["start_ns"]))
        end = stamps[-1]+int(row["backend_ns"])+int(row["diag_ns"])
    check(not (info["pauses"] or info["failed"] or info["skipped"] or info["thread_changes"])
          and len(info["paths"]) == 1, "interrupted_present")
    check(steps[2]-CLOCK_PAD <= opened <= stamps[0] and end <= steps[7]+CLOCK_PAD, "profiler_time")
    need(info["complete"] and stamps[0] <= display[0][0] and stamps[-1] >= display[-1][0], "profiler_coverage")
    coverage(root, stamps, telemetry, round(start*1e9)-offset, steps[3])
    meta = info["metadata"]
    check(meta["version"] == "1" and meta["stream_wait"] == str(int(enabled)) and meta["turnip"] == "1"
          and meta["default_size"] == "2040x1540"
          and all(meta[k] == "0" for k in ("watch_requested", "capture_at_start", "batch_requested",
                                          "trace_files", "adpf_requested"))
          and meta["dxvk_sha256"] == data["libraries"]["libdxvk_d3d9.so"]["input_sha256"],
          "profiler_identity")
    need(all(meta[k] in ("empty", "nonempty") for k in ("dxvk_shader_cache", "dxvk_state_cache", "mesa_cache"))
         and meta["dxvk_config"] not in ("", "unset"), "cache_or_config")
    # Header predates the frame-rate vote. SF periods are checked at every
    # window boundary by drive_series.load. Reject contradictory host changes.
    initial = int(meta.pop("refresh_millihz"))
    check(initial >= 0, "initial_refresh")
    before = [hz for t, hz in rates if opened <= t < display[0][0]]
    during = [hz for t, hz in rates if display[0][0] <= t <= display[-1][0]]
    check(all(59_000 <= hz <= 61_000 for hz in before[-1:]+during), "display_refresh")
    return steps[0], steps[-1], dict(meta, stream_wait=None, switches=switches,
                                     path=next(iter(info["paths"]))), initial or None
