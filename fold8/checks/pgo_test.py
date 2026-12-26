"""Profile identity, rebuild and packaging checks without a game, compiler or phone."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import archive
import pgo


class GamePGO(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.lib = self.root / "libgta4lifted.a"
        self.lib.write_bytes(b"test archive")
        self.profile = self.root / "training.profdata"
        self.profile.write_bytes(b"first run")
        self.key = "a" * 64
        pgo.write(self.profile, schema=pgo.PROFILE, signature=self.key,
                  runs={f"ce-{self.key}-1-2.profraw": "b" * 64}, build_id="123abc",
                  archive="c" * 64, archive_manifest_sha256="d" * 64, apk_sha256="e" * 64, probe=False)

    def test_require_build_id_at_use(self):
        counts = "  L_0178922B:\n    Block counts: [2]\nInstrumentation level: IR\nBinary IDs: \n456def\n"
        with patch.object(pgo.subprocess, "check_output", return_value=counts):
            with self.assertRaisesRegex(ValueError, "build ID mismatch"):
                pgo.prepare(self.root, self.key, False, self.profile, tool="llvm-profdata")
        pgo.write(self.profile, signature=self.key, runs={"sample": "sha"})
        with self.assertRaisesRegex(ValueError, "missing training APK build ID"):
            pgo.prepare(self.root, self.key, False, self.profile, tool="llvm-profdata")

    def test_archive_mode_and_profile_identity(self):
        member = pgo.use_member(self.key, pgo.digest(self.profile))
        use = ("USE", self.key, str(self.profile))
        off = ("OFF", "", "")
        pgo.check_members(["base.o", member], [], use)
        pgo.check_members(["base.o", "table.o"], [], off)
        for names, config in (([member], off), (["table.o"], use), ([member, member], use)):
            with self.subTest(names=names), self.assertRaisesRegex(ValueError, "PGO USE"):
                pgo.check_members(names, [], config)
        self.profile.write_bytes(b"replacement")
        with self.assertRaisesRegex(ValueError, "PGO USE"):
            pgo.check_members([member], [], use)

    def test_partial_instrumentation(self):
        mode = ("GEN", self.key, "")
        symbols = ["__llvm_profile_raw_version"]
        pgo.check_members(["part.o", "table.o"], symbols * 2, mode)
        with self.assertRaisesRegex(ValueError, "instrumentation"):
            pgo.check_members(["part.o", "table.o"], symbols, mode)

    def test_count_alone_does_not_identify_ce(self):
        unrelated = [f"{i:08X}" for i in range(47332)] + ["0178922B"]
        with self.assertRaisesRegex(ValueError, "dispatch addresses"):
            pgo.check_dispatch(unrelated)

    def test_hash_content_not_just_path(self):
        cc, source = self.root / "clang", self.root / "source.c"
        cc.touch()
        source.touch()
        with patch.object(archive.subprocess, "check_output", return_value=f'unit: "{source}"\n'):
            def key():
                return archive.build_key(cc, [f"-fprofile-use={self.profile}"], [source], 1)
            before = key()
            self.profile.write_bytes(b"second run")
            self.assertNotEqual(before, key())

    def test_signature_follows_inputs_across_clones(self):
        def signature(root, flags, code):
            root.mkdir(exist_ok=True)
            cc, src = root / "clang", root / "part.c"
            cc.touch()
            src.write_bytes(code)
            with patch.object(archive.subprocess, "check_output", return_value=f'unit: "{src}"\n'):
                return archive.build_key(cc, flags, [src], 1, portable=True)
        first = signature(self.root / "first", ["-O2"], b"a")
        clone = self.root / "clone"
        self.assertEqual(first, signature(clone, ["-O2"], b"a"))
        self.assertNotEqual(first, signature(clone, ["-O2", "-flto=thin"], b"a"))
        self.assertNotEqual(first, signature(clone, ["-O2"], b"b"))

    def test_reject_wrong_or_changed_training(self):
        with self.assertRaisesRegex(ValueError, "unrelated"):
            pgo.prepare(self.root, "b" * 64, False, self.profile)
        self.profile.write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "changed"):
            pgo.prepare(self.root, self.key, False, self.profile)

    def test_link_profile_and_archive_must_match(self):
        mode, digest, flags = pgo.prepare(self.root, self.key, False, self.profile)
        pgo.record(self.lib, mode, self.key, digest, True, "2")
        link = self.root / "game.profdata"
        self.assertIn(f"-fprofile-use={link}", flags)
        self.assertEqual(pgo.config(self.lib), ("USE", self.key, str(link)))
        link.write_bytes(b"replacement")
        with self.assertRaisesRegex(ValueError, "differs"):
            pgo.config(self.lib)

    def test_legacy_and_training(self):
        self.assertEqual(pgo.config(self.lib), ("OFF", "", ""))
        mode, digest, flags = pgo.prepare(self.root, self.key, True, None)
        self.assertIn("-fprofile-generate", flags)
        pgo.record(self.lib, mode, self.key, digest, False, "2")
        self.assertEqual(pgo.config(self.lib), ("GEN", self.key, ""))
        self.lib.write_bytes(b"replacement")
        with self.assertRaisesRegex(ValueError, "changed"):
            pgo.config(self.lib)

    def test_legacy_only_by_explicit_request(self):
        with self.assertRaisesRegex(ValueError, "missing archive manifest"):
            pgo.archive_info(self.lib)
        bare = pgo.archive_info(self.lib, legacy=True)
        self.assertTrue(bare["legacy"])
        self.assertIsNone(bare["manifest_sha256"])
        self.assertEqual(bare["sha256"], pgo.digest(self.lib))
        off = dict(mode="OFF", signature=None, profile_sha256=None, thinlto=False, opt="1")
        pgo.write(self.lib, **off)
        with self.assertRaisesRegex(ValueError, "current"):
            pgo.archive_info(self.lib)
        self.assertFalse(pgo.archive_info(self.lib, legacy=True)["thinlto"])
        for change in (dict(signature=self.key), dict(thinlto="true"), dict(opt=""), dict(unexpected=True),
                       dict(mode="GEN", signature=self.key)):
            pgo.write(self.lib, **{**off, **change})
            with self.subTest(change=change), self.assertRaises(ValueError):
                pgo.archive_info(self.lib, legacy=True)

    def test_legacy_use_must_keep_its_profile(self):
        profile = self.root / "game.profdata"
        profile.write_bytes(b"data")
        pgo.write(self.lib, mode="USE", signature=self.key, profile_sha256=pgo.digest(profile), thinlto=True, opt="2")
        self.assertEqual(pgo.archive_info(self.lib, legacy=True)["mode"], "USE")
        profile.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "differs"):
            pgo.archive_info(self.lib, legacy=True)

    def test_no_implicit_legacy_or_unbound_training_profile(self):
        pgo.write(self.profile, signature=self.key, runs={"sample": "sha"}, build_id="123abc")
        with self.assertRaisesRegex(ValueError, "profile"):
            pgo.prepare(self.root, self.key, False, self.profile)
        pgo.write(self.lib, mode="GEN", signature=self.key, profile_sha256=None, thinlto=True, opt="2")
        with self.assertRaisesRegex(ValueError, "current"):
            pgo.merge("unused", self.lib, self.root / "merged.profdata", [], apk=None)

    def test_refuse_duplicate_partial_unrelated(self):
        pgo.record(self.lib, "GEN", self.key, None, False, "2")
        raw = self.root / f"ce-{self.key}-7-2.profraw"
        for inputs in ([], [raw, raw], [raw.with_suffix(".part")], [self.root / "ce-b-7-2.profraw"]):
            with self.subTest(inputs=inputs), self.assertRaises(ValueError):
                pgo.merge("unused", self.lib, self.root / "new.profdata", inputs, apk=None)

    def test_refuse_renamed_copy(self):
        pgo.record(self.lib, "GEN", self.key, None, False, "2")
        raw = [self.root / f"ce-{self.key}-7-{n}.profraw" for n in (1, 2)]
        for path in raw:
            path.write_bytes(pgo.RAW_MAGIC + b"identical")
        with patch.object(pgo, "check_run"), self.assertRaisesRegex(ValueError, "duplicate training data"):
            pgo.merge("unused", self.lib, self.root / "new.profdata", raw, apk=None)

    def test_refuse_indexed_profile_renamed_as_raw(self):
        pgo.record(self.lib, "GEN", self.key, None, False, "2")
        raw = self.root / f"ce-{self.key}-7-2.profraw"
        out = self.root / "new.profdata"
        with patch.object(pgo, "check_run") as check, patch.object(pgo.subprocess, "run") as merge:
            for header in (b"\xfflprofi\x81", b"\x81Rforpl\xff", b"\xfflprofr\x81", b"\x81rfo"):
                self.profile.write_bytes(header)
                self.profile.replace(raw)
                with self.subTest(header=header), self.assertRaisesRegex(ValueError, "raw profile"):
                    pgo.merge("unused", self.lib, out, [raw], apk=None)
            check.assert_not_called()
            merge.assert_not_called()

    def test_merge_never_overwrites_a_concurrent_result(self):
        pgo.record(self.lib, "GEN", self.key, None, False, "2")
        raw = self.root / f"ce-{self.key}-7-2.profraw"
        raw.write_bytes(bytes.fromhex("81 72 66 6f 72 70 6c ff") + b"input")
        for data, manifest in ((True, True), (True, False), (False, True)):
            out = self.root / f"{data}-{manifest}.profdata"

            def finish(cmd, check):
                cmd[cmd.index("-o") + 1].write_bytes(b"merged")
                if data:
                    out.write_bytes(b"other profile")
                if manifest:
                    pgo.metadata(out).write_bytes(b"other manifest")

            with self.subTest(data=data, manifest=manifest), patch.object(pgo, "check_run"), \
                    patch.object(pgo.subprocess, "run", side_effect=finish), self.assertRaises(FileExistsError):
                pgo.merge("unused", self.lib, out, [raw], apk=None)
            self.assertEqual(out.read_bytes() if out.exists() else None, b"other profile" if data else None)
            meta = pgo.metadata(out)
            self.assertEqual(meta.read_bytes() if meta.exists() else None, b"other manifest" if manifest else None)

    def test_training_apk(self):
        apk = self.root / "train.apk"
        with zipfile.ZipFile(apk, "w") as package:
            package.writestr("lib/arm64-v8a/libgta4recomp.so", self.key)
        notes = b" __llvm_prf_cnts PROGBITS\n Build ID: 123abc\n"
        with patch.object(pgo.subprocess, "check_output", return_value=notes):
            self.assertEqual(pgo.training_build_id("unused", apk, self.key), "123abc")
            with self.assertRaisesRegex(ValueError, "signatures differ"):
                pgo.training_build_id("unused", apk, "b" * 64)
        for missing in (b"Build ID: 123abc\n", b"__llvm_prf_cnts", notes * 2):
            with patch.object(pgo.subprocess, "check_output", return_value=missing):
                with self.assertRaisesRegex(ValueError, "instrumented training APK"):
                    pgo.training_build_id("unused", apk, self.key)

    def test_profile_build_id(self):
        counters = "  L_0178922B:\n    Block counts: [0, 7]\nInstrumentation level: IR\n"
        for ids in ("", "fff", "123abc\nfff", "123abc"):
            with patch.object(pgo.subprocess, "check_output", return_value=counters + "Binary IDs: \n" + ids):
                if ids == "123abc":
                    pgo.check_run("unused", self.profile, "123abc")
                else:
                    with self.assertRaisesRegex(ValueError, "build ID mismatch"):
                        pgo.check_run("unused", self.profile, "123abc")

    def test_profile_use_requires_fresh_objects(self):
        with self.assertRaisesRegex(ValueError, "omit --reuse"):
            archive.build(None, None, 1, "2", local_registers=True, reuse=self.root, pgo_use=self.profile)

    def test_no_ce_counters(self):
        for text in ("", "  L_0178922B:\n    Block counts: [0, 0]\nInstrumentation level: IR\n",
                     "  unrelated:\n    Block counts: [2]\nInstrumentation level: IR\n"):
            with patch.object(pgo.subprocess, "check_output", return_value=text):
                with self.assertRaisesRegex(ValueError, "missing active CE"):
                    pgo.check_run("unused", self.profile)
