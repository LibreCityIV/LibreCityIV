"""Synthetic public record shapes and traces. No APK, device or private files."""
from pathlib import Path
import tempfile
import unittest

import apk
import build_record as record
import ce
import launch_stop
from launch_test import line
import native_identity as native
import native_inputs
import pgo
import present


def package(mode="OFF"):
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
    return dict(schema=1, package=apk.APP_ID, tag="fold8-ce" if mode == "OFF" else "fold8-ce-use",
                libraries=libs, inputs=inputs, certificate_sha256=digest("cert"), dex_sha256=digest("dex"),
                apk_sha256=digest(["apk", mode]))


def pin(records, data, enabled=True):
    sha, key = data["apk_sha256"], record.identity(data)
    folder = records/sha
    folder.mkdir(exist_ok=True, parents=True)
    (folder/(key+".json")).write_bytes(record.encode(data))
    return dict(apk_sha256=sha, record_sha256=key, stream_wait=enabled)


def profile(root, enabled, stamps):
    state = int(enabled)
    log = root/"run.log"
    setup = ("Game thread started (dir=test, ep=0, turnip=1)\n"
             f"FoldStream enabled={state} trace=1 FoldADPF requested=0 available=0")
    stats = f"FoldStream enabled={state} waits=2 timeouts=1 failed=0 skipped={state} wait_ns=10 sleep_ns=0"
    lines = log.read_text().replace(launch_stop.VERIFIED, "\n"+line("GTA4Fold8", launch_stop.VERIFIED)).splitlines()
    setup = "\n".join(line("GTA4JNI", s) for s in setup.splitlines())
    stats = line("GTA4JNI", stats)
    lines.insert(next(i for i, s in enumerate(lines) if "F10 stop requested" in s), setup)
    lines.insert(next(i for i, s in enumerate(lines) if "STOP_COMPLETE" in s), stats)
    log.write_text("\n".join(lines)+"\n")
    with (root/"fold-profiler-456-1.csv").open("w") as out:
        meta = dict(version=1, dxvk_config="d3d9.maxFrameRate = 30", dxvk_sha256=record.identity(native_inputs.DXVK),
                    turnip=1, default_size="2040x1540", refresh_millihz=60000, dxvk_state_cache="empty",
                    dxvk_shader_cache="empty", mesa_cache="empty", watch_requested=0, batch_requested=0,
                    capture_at_start=0, trace_files=0, adpf_requested=0, stream_wait=state)
        for k, v in meta.items():
            print(f"# {k}={v}", file=out)
        print(",".join(present.FIELDS), file=out)
        for frame, stamp in enumerate(stamps, 1):
            print(f"{frame},1,dev,1,0,{stamp},1,1,1,1,1,0,0,1,1,1,1", file=out)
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

    def test_actual_execution_required(self):
        display = [(10,), (20,)]
        log = self.root/"run.log"
        log.write_text(launch_stop.VERIFIED+"\n"+"\n".join(line(*s) for s in launch_stop.STEPS))
        profile(self.root, False, [8, 15, 23])
        original = log.read_text()
        native.runtime(self.root, package(), False, display)
        with self.assertRaises(native.Rejected):
            native.runtime(self.root, package(), True, display)
        for change in (original*2, original.replace("skipped=0", "skipped=1"),
                       "\n".join(s.replace("456", "457") if "waits=" in s else s for s in original.splitlines()),
                       original.replace("failed=0", "failed=1"), original.replace("turnip=1", "turnip=0")):
            log.write_text(change)
            with self.assertRaises(native.Rejected):
                native.runtime(self.root, package(), False, display)
        log.write_text(original.replace("waits=2 timeouts=1", "waits=0 timeouts=0"))
        with self.assertRaises(native.Missing):
            native.runtime(self.root, package(), False, display)


if __name__ == "__main__":
    unittest.main()
