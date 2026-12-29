"""Synthetic public record shapes and traces. No APK, device or private files."""
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest

import apk
import build_record as record
import ce
import launch_stop
import drive_motion_test as clock
import native_identity as native
import native_inputs
import pgo
import present


def package(mode="OFF", *, lab=False):
    digest = record.identity
    recipe = dict(opt="2", thinlto=True)
    key = digest(recipe)
    profile = None
    if mode == "USE":
        profile = record.seal(schema=pgo.PROFILE, signature=key, archive=digest("gen"),
                              archive_manifest_sha256=digest("gen record"), apk_sha256=digest("train"),
                              build_id="ab"*20, runs={f"ce-{key}-1-2.profraw": digest("sample")},
                              sha256=digest("profile"), probe=False)
    archive = record.seal(schema=pgo.ARCHIVE, mode=mode, signature=key, **recipe, recipe=recipe,
                          lift={"abi": 1}, training=profile, profile_sha256=profile and profile["sha256"],
                          pgo_flags=pgo.flags(mode), sha256=digest(["archive", mode]))
    deps = record.seal(schema=native_inputs.SCHEMA, variant="game", builder="android_deps",
                       tools={"ndk": "r28"}, recipe={"android_deps.sh": digest("script")},
                       inputs=dict(libraries={k: digest(k) for k in native_inputs.SHARED+native_inputs.STATIC},
                                   includes_and_sources={"dxvk": digest("headers")}), sdl_pkgconfig=digest("sdl"))
    inputs = dict(commit="a"*40, source_sha256=digest("source"), ce=ce.specification(), mode=mode,
                  archive=dict(archive, legacy=False, manifest_sha256=digest(archive)), training_id=key,
                  archive_sha256=archive["sha256"], legacy=False, diagnostic=False, fixture=False,
                  runtime_thinlto=True, android={"abi": "arm64-v8a"}, toolchain={"ndk": "r28"},
                  dependencies=deps, turnip_sha256=apk.TURNIP_SHA256)
    def lib(sha):
        return dict(input_sha256=sha, packaged_sha256=sha, build_id=sha[:40])

    libs = {Path(k).name: lib(digest(k)) for k in native_inputs.SHARED}
    for k in ("libc++_shared", "libmain_hook", "libhook_impl", "libgsl_alloc_hook", "libfile_redirect_hook"):
        libs[k+".so"] = lib(digest(k))
    libs[apk.TURNIP_SO] = lib(apk.TURNIP_SHA256)
    libs["libgta4recomp.so"] = lib(digest(["runtime", mode]))
    tag = "fold8-ce" if mode == "OFF" else "fold8-ce-use"
    return dict(schema=1, package=apk.APP_ID+(".lab3" if lab else ""), tag=tag+("-lab" if lab else ""),
                libraries=libs, inputs=inputs, certificate_sha256=digest("cert"), dex_sha256=digest("dex"),
                apk_sha256=digest(["apk", mode, lab]))


def pin(records, data, enabled=True):
    sha, key = data["apk_sha256"], record.identity(data)
    folder = records/sha
    folder.mkdir(exist_ok=True, parents=True)
    (folder/(key+".json")).write_bytes(record.encode(data))
    return dict(apk_sha256=sha, record_sha256=key, stream_wait=enabled)


def log_line(epoch, tag, message):
    stamp = datetime.fromtimestamp(epoch, timezone.utc).strftime("%m-%d %H:%M:%S.%f")[:-3]
    tid = {"GTA4Fold8": 456, "GTA4Native": 480}.get(tag, 487)
    return f"{stamp}   456 {tid:5} I {tag:<8}: {message}"


def session(enabled, start):
    """One verified launch. FoldStream stats are written inside stopServices."""
    state = int(enabled)
    events = [(-13, "GTA4Fold8", launch_stop.VERIFIED),
              (-12, "GTA4JNI", "Game thread started (dir=test, ep=0, turnip=1)"),
              (-12, "GTA4JNI", f"FoldStream enabled={state} trace=1 FoldADPF requested=0 available=0"),
              (-11, "GTA4JNI", "Dispatching guest entry 0178922B")]
    for msg in ("Build: aarch64 clang 18", "Presenter: Enabling frame rate limiter (30.0 FPS)",
                "  Present mode:    VK_PRESENT_MODE_FIFO_KHR (dynamic: no)", "  Buffer size:     2040x1540"):
        events.append((-10, "GTA4Native", "info:  "+msg))
    for i in range(-9, 192):
        msg = (f"[FOLD8_TELEM] frame={300+i*30} fps=30.00 p99_ms=33.33 watts=0.000 usb_w=0.000 "
               "batt_w=0.000 cpu7_mhz=0 kgsl_mhz=0 kgsl_busy=0")
        events.append((i, "GTA4JNI", msg))
    stats = f"FoldStream enabled={state} waits=2 timeouts=1 failed=0 skipped={state} wait_ns=10 sleep_ns=0"
    stop = [*launch_stop.STEPS[:4], ("GTA4JNI", stats), *launch_stop.STEPS[4:]]
    events.extend((192, tag, msg) for tag, msg in stop)
    return "\n".join(log_line(start+t, tag, msg) for t, tag, msg in events)+"\n"


def profile(root, enabled, start):
    origin = start*10**9-sum(clock.OFFSETS)
    (root/"run.log").write_text(session(enabled, start))
    with (root/f"fold-profiler-456-{origin-11*10**9}.csv").open("w") as out:
        config = "d3d9.deferSurfaceCreation = True; d3d9.maxFrameRate = 30; d3d9.supportDFFormats = False"
        meta = dict(version=1, dxvk_config=config, dxvk_sha256=record.identity(native_inputs.DXVK),
                    turnip=1, default_size="2040x1540", refresh_millihz=60000, dxvk_state_cache="empty",
                    dxvk_shader_cache="empty", mesa_cache="empty", watch_requested=0, batch_requested=0,
                    capture_at_start=0, trace_files=0, adpf_requested=0, stream_wait=int(enabled))
        for k, v in meta.items():
            print(f"# {k}={v}", file=out)
        print(",".join(present.FIELDS), file=out)
        for frame in range(1, 6031):
            stamp = origin+(frame-300)*10**9//30-1_000_000
            print(f"{frame},1234,dev,1,0x00000000,{stamp},{frame*1000},100,10,100,10,0,0,1,1,1,1", file=out)
        print("# dropped=0\n# limited=0\n# end=1", file=out)


class IdentityTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)

    def test_exact_difference(self):
        a, b = package(), package("USE")
        arms = dict(A=pin(self.root, a), B=pin(self.root, b))
        native.builds(self.root, arms, "pgo")
        for changed in (dict(b, certificate_sha256=record.identity("different")),
                        dict(b, inputs=dict(b["inputs"], source_sha256=record.identity("different"))),
                        dict(b, inputs=dict(b["inputs"], fixture=True))):
            with self.assertRaises(native.Rejected):
                native.builds(self.root, dict(arms, B=pin(self.root, changed)), "pgo")
        for change in ("stream_wait", "pgo"):
            with self.assertRaises(native.Rejected):
                native.builds(self.root, dict(arms, B=pin(self.root, b, False)), change)
        native.builds(self.root, dict(arms, B=pin(self.root, a, False)), "stream_wait")
        with self.assertRaises(native.Rejected):
            native.builds(self.root, dict(arms, B=arms["A"]), "stream_wait")

    def test_missing_and_modified_build(self):
        data = package()
        arm = pin(self.root, data)
        path, = self.root.glob("*/*.json")
        path.write_bytes(record.encode(dict(data, tag="changed")))
        with self.assertRaisesRegex(native.Rejected, "digest"):
            native.build(self.root, arm)
        path.unlink()
        with self.assertRaises(native.Missing):
            native.build(self.root, arm)

    def test_lab_tag_and_package_are_bound(self):
        lab = package(lab=True)
        native.build(self.root, pin(self.root, lab))
        for change in (dict(lab, package=apk.APP_ID), dict(lab, tag="fold8-ce"), dict(lab, package=apk.APP_ID+".lab2")):
            with self.assertRaisesRegex(native.Rejected, "package"):
                native.build(self.root, pin(self.root, change))
        with self.assertRaises(native.Rejected):
            native.builds(self.root, dict(A=pin(self.root, package()), B=pin(self.root, lab, False)), "stream_wait")

    def test_actual_execution_required(self):
        original = session(False, clock.START)
        def verify(log, enabled=False):
            return native.launch(log, enabled, clock.START, sum(clock.OFFSETS), timezone.utc)

        verify(original)
        with self.assertRaises(native.Rejected):
            verify(original, True)
        for change in (original*2, original.replace("skipped=0", "skipped=1"),
                       "\n".join(s.replace("456", "457") if "waits=" in s else s for s in original.splitlines()),
                       original.replace("failed=0", "failed=1"), original.replace("turnip=1", "turnip=0")):
            with self.assertRaises(native.Rejected):
                verify(change)
        with self.assertRaises(native.Missing):
            verify(original.replace("waits=2 timeouts=1", "waits=0 timeouts=0"))

        message = log_line(clock.START+192, "GTA4JNI", native.WAKE)
        stop = log_line(clock.START+192, "GTA4JNI", "WM_CLOSE requested")
        wake = original.replace(stop, message+"\n"+stop)
        self.assertEqual(verify(wake)[-1], (native.WAKE,))
        for log in (wake.replace(message, message.replace("GTA4JNI", "GTA4Native")),
                    wake.replace(message, message+"\n"+message), original+message):
            with self.assertRaises(native.Rejected):
                verify(log)


if __name__ == "__main__":
    unittest.main()
