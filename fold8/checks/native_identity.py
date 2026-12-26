"""Offline build and runtime evidence for native FoldDrive comparisons.

Read apk.publish records by both digests. The verified controller target binds
the record to the launch. A FoldStream comparison also requires a traced loader
wait in each session. Requested settings alone cannot establish execution.
"""
import csv
from pathlib import Path
import re

import apk
import build_record as record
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
    check(data["schema"] == 1 and data["package"] == apk.APP_ID and inp["ce"] == ce.specification()
          and inp["android"]["abi"] == "arm64-v8a" and inp["mode"] in ("OFF", "USE")
          and all(inp[k] is False for k in ("diagnostic", "fixture", "legacy")) and not inp.get("pass953")
          and data["tag"] == ("fold8-ce" if inp["mode"] == "OFF" else "fold8-ce-use"), "package")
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


def runtime(root, data, enabled, display):
    """Require the same launch, profiler and actual loader path over the display capture."""
    log = (root/"run.log").read_text(errors="replace")

    def one(pattern):
        matches = re.findall(pattern, log, re.M)
        need(matches, "missing_runtime_evidence")
        check(len(matches) == 1, "multiple_launches_or_settings")
        return matches[0]

    check(log.count(launch_stop.VERIFIED) == log.count("F10 stop requested") == 1
          and log.count("Game thread started (") == 1 and log.count("STOP_COMPLETE") == 1
          and not re.search(r"Fatal signal|FATAL EXCEPTION|WM_(?:CLOSE|QUIT) timeout", log), "launch_failure")
    markers = (launch_stop.VERIFIED, "Game thread started (", "FoldStream enabled=",
               "F10 stop requested", "STOP_COMPLETE")
    events = [m for line in log.splitlines() if (m := launch_stop.EVENT.search(line))
              and m[4].strip().startswith(markers)]
    need(len(events) >= 6, "launch_identity")
    check(len({m[1] for m in events}) == 1 and [m[3] for m in events] ==
          ["GTA4Fold8", "GTA4JNI", "GTA4JNI", "GTA4Fold8", "GTA4JNI", "GTA4Fold8"], "mixed_launch")
    check(one(r"Game thread started \(.*ep=(\d+), turnip=(\d+)\)") == ("0", "1"), "episode_or_driver")
    state = str(int(enabled))
    stream, trace, requested, available = one(
        r"FoldStream enabled=(\d+) trace=(\d+) FoldADPF requested=(\d+) available=(\d+)")
    check((stream, requested, available) == (state, "0", "0"), "applied_flags")
    need(trace == "1", "stream_trace")
    flag, waits, timeouts, failed, skipped = map(int, one(
        r"FoldStream enabled=(\d+) waits=(\d+) timeouts=(\d+) failed=(\d+) skipped=(\d+)"))
    check(flag == int(enabled) and not failed and skipped <= timeouts <= waits
          and (enabled or not skipped), "stream_counters")
    check(log.index(launch_stop.VERIFIED) < log.index("Game thread started (") < log.index("FoldStream enabled=")
          < log.index("F10 stop requested") < log.rindex("FoldStream enabled=") < log.index("STOP_COMPLETE"),
          "launch_order")
    need(waits, "no_loader_wait")
    profiles = list(root.glob("fold-profiler-*.csv"))
    need(profiles, "missing_profiler")
    check(len(profiles) == 1, "multiple_profiles")
    check(profiles[0].name.startswith(f"fold-profiler-{events[0][1]}-"), "profiler_process")
    with profiles[0].open() as stream:
        keys = [line.partition("=")[0] for line in stream if line.startswith("# ") and not line.startswith("# pause=")]
        check(len(keys) == len(set(keys)), "repeated_profiler_metadata")
        stream.seek(0)
        info = present.summarize(stream)
        stream.seek(0)
        stamps = [int(r["start_ns"]) for r in csv.DictReader(present.rows(stream, {}, []))]
    check(not (info["pauses"] or info["failed"] or info["skipped"] or info["thread_changes"]),
          "interrupted_present")
    need(info["complete"] and stamps[0] <= display[0][0] and stamps[-1] >= display[-1][0], "profiler_coverage")
    meta = info["metadata"]
    check(meta["version"] == "1" and meta["stream_wait"] == state and meta["turnip"] == "1"
          and meta["default_size"] == "2040x1540" and 59_000 <= int(meta["refresh_millihz"]) <= 61_000
          and all(meta[k] == "0" for k in ("watch_requested", "capture_at_start", "batch_requested",
                                          "trace_files", "adpf_requested"))
          and meta["dxvk_sha256"] == data["libraries"]["libdxvk_d3d9.so"]["input_sha256"],
          "profiler_identity")
    need(all(meta[k] in ("empty", "nonempty") for k in ("dxvk_shader_cache", "dxvk_state_cache", "mesa_cache"))
         and meta["dxvk_config"] not in ("", "unset"), "cache_or_config")
    return stamps[0], stamps[-1], dict(meta, stream_wait=None)
