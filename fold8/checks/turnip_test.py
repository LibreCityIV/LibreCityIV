"""Verify the Fold8 APK rejects stale DXVK dependencies without building an APK."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

import apk
import build_record
import ce
import native_inputs

from apk import verify_dxvk

MARKERS = (b"Fold8 missing Vulkan hook", b"Fold8 requires Mesa Turnip",
           b"Fold8 Android refresh", b"Fold8 texture budget", b"Fold8 display clock",
           b"FoldRotate current=", b"Fold8 acquire v3", b"gta4_dxvk_window_api_v1",
           b"gta4_android_acquire_window_v1", b"gta4_android_release_window_v1")
GAME = (*MARKERS, b"fold8_post_init_v1", b"/fold-ps12")


class TurnipPackaging(unittest.TestCase):
    def test_ce_contract(self):
        self.assertEqual(ce.check_contract()["dispatch_count"], 47333)

    def test_ce_link_and_optional_adpf(self):
        names = ["L_0178922B", "L_01627500"]
        apk.check_linked_game(names, names[::-1] + ["L_01627500_orig"], ["dlsym"])
        for linked in (names[1:], names * 2, names + ["L_01627501"]):
            with self.assertRaisesRegex(SystemExit, "Linked CE"):
                apk.check_linked_game(names, linked, [])
        with self.assertRaisesRegex(SystemExit, "optional"):
            apk.check_linked_game(names, names, ["APerformanceHint_createSession@LIBANDROID"])

    def test_finder_metadata_is_not_a_source(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            main = root / "android/app/src/main"
            checks = root / "fold8/checks"
            source = root / "runtime/example.c"
            adreno = root / "tools/android/fold8-adrenotools.patch"
            common = [checks / "android.py", checks / "native_inputs.py", checks / "ce.py",
                      checks / "build_record.py", checks / "ce_toolchain.py", checks / "lift.py",
                      checks.parent / "evidence/layout.txt", checks.parent / "ce.json",
                      root / "cmake/Runtime.cmake"]
            table = checks / "android/table.c"
            for f in (checks / "apk.py", checks / "apk_jars.txt", checks / "pgo.py", *common, table,
                      main / "AndroidManifest.xml", root / "tools/android/stage_adrenotools.py", adreno,
                      root / "tools/android/apply_dxvk_android_patch.py",
                      root / "tools/android/fold8_clock.h", root / "tools/android/fold8_rotation.py", source):
                f.parent.mkdir(parents=True, exist_ok=True)
                f.touch()
            with patch.multiple(apk, ROOT=root, HERE=checks, MAIN=main):
                before = apk.sources()
                source.with_name(".DS_Store").write_bytes(b"metadata")
                self.assertEqual(before, apk.sources())
                for dep in (adreno, *common, root / "tools/android/fold8_clock.h",
                            root / "tools/android/fold8_rotation.py"):
                    with self.subTest(dependency=dep.name):
                        dep.write_text("patch changed")
                        self.assertNotEqual(before, apk.sources())
                        dep.write_bytes(b"")
                        self.assertEqual(before, apk.sources())
                fixture = apk.sources(True)
                table.write_text("int fixture;")
                self.assertNotEqual(fixture, apk.sources(True))
                self.assertEqual(before, apk.sources())
                source.write_text("int changed;")
                self.assertNotEqual(before, apk.sources())

    def test_require_all_fold8_hooks(self):
        verify_dxvk(b"\0".join(GAME))
        for missing in GAME:
            with self.subTest(missing=missing), self.assertRaises(SystemExit):
                verify_dxvk(b"\0".join(m for m in GAME if m != missing))
        for extra in (b"fold8_post_control", b"FOLD8_PASS_STATS", b"Fold8Shader"):
            with self.subTest(extra=extra), self.assertRaises(SystemExit):
                verify_dxvk(b"\0".join((*GAME, extra)))
        for builder in ("android_deps", "vk_draw_build"):
            files = native_inputs.recipe(builder, "game")
            self.assertIn("fold8/checks/gpu_shader_post.py", files)
            self.assertNotIn("fold8/checks/gpu_pass_patch.py", files)
        for variant, extra in (("trace", b"fold8_dxvk_marker"),
                               ("gpu-capture", b"FOLD8_PASS_STATS\0Fold8Shader"),
                               ("gpu-post", b"FOLD8_PASS_STATS\0fold8_post_control\0fold8_post_init_v1")):
            binary = b"\0".join((*MARKERS, extra))
            verify_dxvk(binary, variant)
            with self.assertRaises(SystemExit):
                verify_dxvk(binary)
        with self.assertRaises(SystemExit):
            verify_dxvk(b"\0".join((*MARKERS, b"FOLD8_PASS_STATS", b"fold8_post_control")), "gpu-post")

    def test_dependency_set_pins_contents_not_mtime(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in native_inputs.SHARED + native_inputs.STATIC:
                path = root / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(b"\0".join(GAME) if name == native_inputs.DXVK else b"x")
            for name in apk.PREFIXES.values():
                path = root / name / ("Inc" if name == "DirectXMath" else "include") / "test.h"
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_text("v1")
            pc = root / "sdl2/lib/pkgconfig/sdl2.pc"
            pc.parent.mkdir()
            pc.write_text("prefix=/original\nLibs: -lSDL2\n")
            tools = {"ndk": "test", "compiler_sha256": {"clang": "test"}}
            base = build_record.seal(schema=native_inputs.SCHEMA, tools=tools,
                                     builder="android_deps", variant="game",
                                     recipe=native_inputs.recipe("android_deps", "game"),
                                     inputs=native_inputs.inputs(root), sdl_pkgconfig=native_inputs.sdl_config(root))
            native_inputs.check_base(root, base, tools)
            for field in tools:
                with self.assertRaisesRegex(SystemExit, "NDK"):
                    native_inputs.check_base(root, base, dict(tools, **{field: "different"}))
            data = build_record.seal(schema=native_inputs.SCHEMA, tools=tools,
                                     builder="vk_draw_build", variant="game",
                                     recipe=native_inputs.recipe("vk_draw_build", "game"),
                                     inputs=native_inputs.inputs(root), sdl_pkgconfig=native_inputs.sdl_config(root),
                                     base=base)
            (root / native_inputs.MANIFEST).write_bytes(build_record.encode(data))
            self.assertEqual(native_inputs.checked(root, "game"), data)
            for item in (path, root / native_inputs.SHARED[0], root / native_inputs.STATIC[0]):
                st, old = item.stat(), item.read_bytes()
                item.write_bytes(b"z" * len(old))
                os.utime(item, ns=(st.st_atime_ns, st.st_mtime_ns))
                with self.assertRaisesRegex(SystemExit, "libraries, headers"):
                    native_inputs.checked(root, "game")
                with self.assertRaisesRegex(SystemExit, "Stage 1 libraries"):
                    native_inputs.check_base(root, base, tools)
                item.write_bytes(old)
            with self.assertRaisesRegex(SystemExit, "variant"):
                native_inputs.checked(root, "trace")
            pc.write_text("prefix=/other\nLibs: -lSDL2 -lother\n")
            with self.assertRaisesRegex(SystemExit, "SDL2 settings"):
                native_inputs.checked(root, "game")
            (root / native_inputs.MANIFEST).write_bytes(build_record.encode(dict(data, variant="trace")))
            with self.assertRaisesRegex(ValueError, "record changed"):
                native_inputs.checked(root, "trace")
            pc.write_text("prefix=/other\nLibs: -lSDL2\n")
            (root/native_inputs.DXVK).write_bytes(b"\0".join((*MARKERS, b"FOLD8_PASS_STATS",
                                                            b"fold8_post_control", b"fold8_post_init_v1")))
            post = build_record.seal(schema=native_inputs.SCHEMA, tools=tools, base=base,
                                     builder="vk_draw_build", variant="gpu-post",
                                     recipe=native_inputs.recipe("vk_draw_build", "gpu-post"),
                                     inputs=native_inputs.inputs(root), sdl_pkgconfig=native_inputs.sdl_config(root))
            receipt = root / native_inputs.MANIFEST
            receipt.write_bytes(build_record.encode(post))
            self.assertEqual(native_inputs.checked(root, "gpu-post"), post)
            receipt.write_bytes(build_record.encode(dict(post, post="legacy")))
            with self.assertRaisesRegex(ValueError, "fields"):
                native_inputs.checked(root, "gpu-post")

    def test_changed_link_output_or_object_cannot_be_reused(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            inputs = dict(source_sha256="code", toolchain={}, runtime_thinlto=True,
                          dependencies={"inputs": {"includes_and_sources": {}}})
            build = apk.build_directory(root, "ce", inputs)
            with patch.object(apk, "ROOT", root / "other"):
                self.assertNotEqual(build, apk.build_directory(root, "ce", inputs))
            elf = build / "libgta4recomp.so"
            obj = build / "game.o"
            links = []

            def ninja(*args):
                if not elf.exists():
                    build.mkdir(parents=True)
                    elf.write_bytes(b"OFF")
                    obj.write_bytes(b"OFF")
                    links.append(1)
                return [elf]

            with patch.object(apk, "native", ninja):
                for _ in range(2):
                    apk.cached_native(None, None, None, build)
                self.assertEqual(len(links), 1)
                for i, item in enumerate((elf, obj), 2):
                    st = item.stat()
                    item.write_bytes(b"USE")
                    os.utime(item, ns=(st.st_atime_ns, st.st_mtime_ns))
                    apk.cached_native(None, None, None, build)
                    self.assertEqual(len(links), i)
                    self.assertEqual(item.read_bytes(), b"OFF")

    def test_signed_zip_payload_and_last_good_package(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            name = "libdxvk_d3d9.so"
            dxvk, code = b"\0".join(GAME), b"dex"
            libs = {name: {"packaged_sha256": hashlib.sha256(dxvk).hexdigest()}}
            dex = hashlib.sha256(code).hexdigest()
            dest, src = work / "fold8-fixture.apk", work / "signed.apk"
            for lib, blob in ((dxvk + b"!", code), (dxvk, b"bad"), (dxvk, code)):
                with zipfile.ZipFile(src, "w") as z:
                    z.writestr("resources.arsc", b"")
                    z.writestr("lib/arm64-v8a/" + name, lib)
                    z.writestr("classes.dex", blob)
                if (lib, blob) != (dxvk, code):
                    with self.assertRaisesRegex(SystemExit, "Packaged bytes differ"):
                        apk.check_payload(src, libs, dex, "game")
            apk.check_payload(src, libs, dex, "game")
            record = apk.publish(src, dest, {}, {"apk_sha256": apk.sha(src)})
            good = apk.sha(dest)
            src.write_bytes(b"invalid")
            with self.assertRaises(SystemExit):
                apk.publish(src, dest, {}, {"apk_sha256": good})
            self.assertEqual(apk.sha(dest), good)
            self.assertEqual(json.loads(record.read_bytes())["apk_sha256"], good)

    def test_isolated_device_build_never_replaces_the_control(self):
        args = SimpleNamespace(fixture=False, legacy_archive=False, diagnostic=False,
                               dxvk_variant="game", pgo=("OFF", "", ""), lab=True)
        self.assertEqual(apk.package_tag(args), "ce-lab")
        args.fixture = True
        with self.assertRaisesRegex(SystemExit, "fixture"):
            apk.package_tag(args)
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            src, lab, stock = [base / s for s in ("signed.apk", "fold8-ce-lab.apk", "fold8-ce.apk")]
            src.write_bytes(b"trial")
            stock.write_bytes(b"keep")
            out = {"apk_sha256": apk.sha(src)}
            with self.assertRaisesRegex(SystemExit, "destination"):
                apk.publish(src, stock, {}, out, app_id=apk.LAB_ID)
            with self.assertRaisesRegex(SystemExit, "destination"):
                apk.publish(src, lab, {}, out)
            record = apk.publish(src, lab, {}, out, app_id=apk.LAB_ID)
            self.assertEqual(json.loads(record.read_text())["package"], "com.gta4recomp.fold8.lab3")
            self.assertEqual(stock.read_bytes(), b"keep")

    def test_training_and_control_destinations(self):
        args = SimpleNamespace(fixture=False, legacy_archive=False, diagnostic=False,
                               dxvk_variant="game", pgo=("GEN", "", ""))
        self.assertEqual(apk.package_tag(args), "ce-gen")
        args.legacy_archive = True
        with self.assertRaises(SystemExit):
            apk.package_tag(args)
        args.pgo = ("USE", "", "")
        self.assertEqual(apk.package_tag(args), "ce-use-legacy")
        args.diagnostic = True
        self.assertIn("diagnostic", apk.package_tag(args))
