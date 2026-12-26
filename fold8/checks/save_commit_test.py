"""Restart the real CE save writer and recovery code on private synthetic slots."""
from itertools import product
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from iv_save_test import fixture

PROBE = Path(__file__).resolve().parent / "audit/save_commit.c"
MEM = PROBE.parents[3] / "runtime/core/mem.c"
PRIOR = b"opaque prior version"
LIVE = bytes(fixture(missions=1))
NEW = bytes(fixture(missions=2))


@unittest.skipUnless(sys.platform in ("darwin", "linux") and shutil.which("clang"),
                     "requires macOS or Linux with clang")
class SaveCommitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.exe = Path(tmp.name) / "commit"
        strip = "-Wl,-dead_strip" if sys.platform == "darwin" else "-Wl,--gc-sections"
        subprocess.run(["clang", "-std=gnu11", "-O1", "-DGTA4_FOLD8_CE=1", "-fvisibility=hidden",
                        "-ffunction-sections", "-fdata-sections", strip, "-pthread", PROBE, MEM,
                        "-o", cls.exe], check=True, timeout=60)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.slot = Path(tmp.name) / "SGTA400"
        self.backup = self.slot.with_suffix(".bak")

    def seed(self, live=LIVE, backup=PRIOR):
        self.slot.unlink(missing_ok=True)
        self.backup.unlink(missing_ok=True)
        if live is not None:
            self.slot.write_bytes(live)
        if backup is not None:
            self.backup.write_bytes(backup)

    def run_child(self, data=None, fault="", expected=0, writer="guest", path=None, episode="iv"):
        op = "recover" if data is None else writer
        env = {"HOME": str(self.slot.parent)}
        env["TEST_EPISODE" if op == "import" else "GTA4_EPISODE"] = episode
        proc = subprocess.run([self.exe, op, (path or self.slot).name, fault],
                              input=data, capture_output=True,
                              cwd=self.slot.parent, env=env, timeout=10)
        if fault.startswith(("before-", "after-")):
            self.assertEqual(proc.returncode, 80, proc.stderr)
        else:
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(int(proc.stdout), expected, (op, fault))

    def check_files(self, live, backup):
        self.assertEqual(self.slot.read_bytes(), live)
        paths = {self.slot}
        if backup is not None:
            self.assertEqual(self.backup.read_bytes(), backup)
            paths.add(self.backup)
        self.assertEqual(set(self.slot.parent.iterdir()), paths)

    def test_guest_operations_cannot_bypass_slot_publication(self):
        source = self.slot.with_name("candidate")
        for op, data, fault in (("copy", b"", ""), ("copy", NEW[:-1], ""),
                                ("copy", NEW, "exclusive"), ("move", NEW, ""),
                                ("copy", NEW, "sync-second")):
            with self.subTest(op=op, size=len(data), fault=fault):
                self.seed(LIVE, None)
                source.write_bytes(data)
                self.run_child(b"", fault, -1, op)
                self.assertEqual(source.read_bytes(), data)
                source.unlink()
                self.run_child()
                self.check_files(LIVE, None)
        self.seed(LIVE, None)
        source.write_bytes(NEW)
        self.run_child(b"", writer="copy")
        self.assertEqual(source.read_bytes(), NEW)
        source.unlink()
        self.check_files(NEW, LIVE)
        self.seed(None, None)
        source.write_bytes(NEW)
        self.run_child(b"", writer="move")
        self.check_files(NEW, None)

    def test_guest_copy_cannot_rotate_its_own_source(self):
        self.seed(LIVE, NEW)
        self.run_child(b"", "own-backup", -1, "copy")
        self.check_files(LIVE, NEW)

    def test_guest_cannot_write_private_slot_files(self):
        source = self.slot.with_name("candidate")
        for suffix in (".bak", ".bak.tmp", ".tmp"):
            for operation in ("guest", "copy", "move", "delete"):
                with self.subTest(operation=operation, suffix=suffix):
                    self.seed(NEW[:-1], None)
                    staged = self.slot.with_suffix(".bak.tmp")
                    staged.write_bytes(LIVE)
                    source.write_bytes(NEW[:-2])
                    self.run_child(NEW, "reserved" if operation == "guest" else "", -1,
                                   operation, self.slot.with_suffix(suffix))
                    self.assertEqual(source.read_bytes(), NEW[:-2])
                    source.unlink()
                    self.assertEqual(staged.read_bytes(), LIVE)
                    self.run_child(expected=1)
                    self.check_files(LIVE, LIVE)

    def test_unknown_pair_cannot_rotate_the_only_known_iv_copy(self):
        source = self.slot.with_name("candidate")
        for writer in ("copy", "guest", "write"):
            with self.subTest(writer=writer):
                self.seed(NEW[:1], LIVE)
                source.write_bytes(NEW[:2])
                self.run_child(NEW[:2], expected=-1, writer=writer)
                self.assertEqual(source.read_bytes(), NEW[:2])
                source.unlink()
                self.check_files(NEW[:1], LIVE)
                self.run_child(NEW)
                self.check_files(NEW, NEW[:1])

    def test_interrupted_opaque_copy_keeps_last_complete_generation(self):
        source = self.slot.with_name("candidate")
        for interruption in ("", "after-live"):
            with self.subTest(interruption=interruption):
                self.seed(LIVE, PRIOR)
                source.write_bytes(NEW[:1])
                self.run_child(b"", interruption, writer="copy")
                source.unlink()
                self.run_child()
                self.check_files(NEW[:1], LIVE)
                source.write_bytes(NEW[:2])
                self.run_child(b"", expected=-1, writer="copy")
                source.unlink()
                self.run_child()
                self.check_files(NEW[:1], LIVE)

    def test_non_slot_copy_still_allows_empty_files(self):
        self.slot = self.slot.with_name("ordinary.dat")
        self.seed(LIVE, None)
        source = self.slot.with_name("candidate")
        source.write_bytes(b"")
        self.run_child(b"", writer="copy")
        source.unlink()
        self.check_files(b"", None)

    def test_guest_operations_cannot_steal_a_pending_write(self):
        for fault in ("move-pending", "copy-pending", "delete-live", "delete-live-wide"):
            with self.subTest(fault=fault):
                self.seed(LIVE, None)
                self.run_child(NEW[:-1], fault, -1)
                self.run_child()
                self.check_files(LIVE, None)
                self.run_child(NEW, fault)
                self.check_files(NEW, LIVE)

    def test_interrupted_publication(self):
        retry = bytes(fixture(missions=3))
        for step, live in (("before-live", LIVE), ("after-live", NEW),
                           ("before-backup", NEW), ("after-backup", NEW),
                           ("before-rollback", NEW), ("after-rollback", LIVE)):
            with self.subTest(step=step):
                self.seed()
                self.run_child(NEW, step)
                self.run_child()
                self.check_files(live, LIVE if step == "after-backup" else PRIOR)
                self.run_child(retry)
                self.check_files(retry, live)

    def test_notice_survives_settings_until_another_save(self):
        for fault in ("sync-first", "sync-second", "fail-live", "fail-backup", "sync-dir"):
            with self.subTest(fault=fault):
                self.seed()
                self.run_child(NEW, fault, writer="notice")
                self.slot.with_name("ProfileSettings").unlink()
                self.slot.with_name("SGTA401").unlink()
                opaque = self.slot.with_name("SGTA402")
                self.assertEqual(opaque.read_bytes(), NEW[:8])
                opaque.unlink()
                self.check_files(NEW, LIVE)

    def test_interrupted_recovery(self):
        for step in ("before-live", "after-live"):
            with self.subTest(step=step):
                self.seed(None, LIVE)
                self.run_child(fault=step)
                self.run_child(expected=int(step == "before-live"))
                self.check_files(LIVE, LIVE)
                self.run_child()
                self.check_files(LIVE, LIVE)

    def test_failed_publication_then_retry(self):
        for writer in ("write", "guest"):
            faults = ["full", "sync-first", "sync-second", "invalid-first", "invalid-second",
                      "fail-live", "fail-backup", "read-slot", "compare"]
            faults.append("short-write" if writer == "write" else "invalid-flush")
            for fault in faults:
                with self.subTest(writer=writer, fault=fault):
                    self.seed()
                    self.run_child(NEW, fault, -1, writer)
                    self.check_files(LIVE, PRIOR)
                    self.run_child(NEW, writer=writer)
                    self.check_files(NEW, LIVE)

    def test_failed_recovery_then_retry(self):
        for fault in ("full", "sync-first", "invalid-first", "fail-live", "read-slot"):
            with self.subTest(fault=fault):
                self.seed(b"", LIVE)
                self.run_child(fault=fault, expected=-1)
                self.check_files(b"", LIVE)
                self.run_child(expected=1)
                self.check_files(LIVE, LIVE)

    def test_directory_sync_error_after_rename(self):
        # A visible rename is not confirmation that the directory is durable.
        for writer in ("write", "guest"):
            with self.subTest(writer=writer):
                self.seed()
                self.run_child(NEW, "sync-dir", -1, writer)
                self.check_files(NEW, LIVE)
                self.run_child()
                self.check_files(NEW, LIVE)
                self.run_child(PRIOR, writer=writer)
                self.check_files(PRIOR, NEW)
        with self.subTest(op="recover"):
            self.seed(None, LIVE)
            self.run_child(fault="sync-dir", expected=-1)
            self.check_files(LIVE, LIVE)
            self.run_child()
            self.check_files(LIVE, LIVE)

    def test_opaque_slots_survive_recovery_and_rotation(self):
        for data in (b"?", fixture("TLAD - Test"), fixture("TBoGT - Test")[:-1],
                     fixture(stats_size=0x1729)):
            with self.subTest(prefix=data[:40]):
                self.seed()
                self.run_child(data)
                self.run_child()
                self.check_files(data, LIVE)
                self.run_child(NEW)
                self.check_files(NEW, data)

    def test_incomplete_candidates_never_replace_a_slot(self):
        for writer in ("write", "guest"):
            for candidate in (b"", NEW[:-1], NEW[:-1] + b"!"):
                with self.subTest(writer=writer, size=len(candidate)):
                    backup = PRIOR if writer == "write" else None
                    self.seed(LIVE, backup)
                    for _ in range(2):
                        self.run_child(candidate, expected=-1, writer=writer)
                        self.check_files(LIVE, backup)
                        self.run_child()
                        self.check_files(LIVE, backup)
                    self.run_child(NEW, writer=writer)
                    self.check_files(NEW, LIVE)

    def test_invalid_live_cannot_replace_backup(self):
        self.seed(NEW[:-1], LIVE)
        self.run_child(NEW)
        self.check_files(NEW, LIVE)

    def test_different_truncations_cannot_displace_live_and_backup(self):
        self.seed(LIVE, None)
        stats = 0x110 + sum(9 + i for i in range(13)) + 5
        for data in (NEW[:0x110], NEW[:0x118], NEW[:0x110] + b"!" + NEW[0x111:],
                     NEW[:stats] + bytes(4) + NEW[stats+4:],
                     NEW[:stats] + b"\xff" * 4 + NEW[stats+4:]):
            with self.subTest(size=len(data)):
                self.run_child(data, expected=-1)
                self.check_files(LIVE, None)

    def test_short_ce_prefixes_leave_the_original_in_place(self):
        for n in (16, 64, 200):
            with self.subTest(size=n):
                self.seed(LIVE, None)
                self.run_child(NEW[:n], expected=-1)
                self.run_child(NEW[:n+1], expected=-1)
                self.run_child()
                self.check_files(LIVE, None)

    def test_short_prefix_in_episode_context_is_opaque(self):
        for episode in ("tlad", "tbogt"):
            with self.subTest(episode=episode):
                self.seed(LIVE, None)
                self.run_child(NEW[:16], episode=episode)
                self.run_child(episode=episode)
                self.check_files(NEW[:16], LIVE)

    def test_identical_retry_preserves_distinct_backup(self):
        for data in (NEW[:10], b"?", NEW, fixture("TLAD - Test")):
            with self.subTest(prefix=data[:40]):
                self.seed(LIVE, None)
                self.run_child(data)
                self.check_files(data, LIVE)
                self.run_child(data)
                self.check_files(data, LIVE)

    def test_equal_size_different_final_block(self):
        data = bytearray(LIVE)
        data[-9] ^= 1
        self.seed()
        self.run_child(data)
        self.check_files(data, LIVE)

    def test_interruption_without_prior_backup(self):
        for data in (NEW, NEW[:10], fixture("TBoGT - Test")):
            with self.subTest(prefix=data[:40]):
                self.seed(LIVE, None)
                self.run_child(data, "after-live")
                self.run_child()
                self.check_files(data, LIVE)
                self.run_child()
                self.run_child(data)
                self.check_files(data, LIVE)

    def test_previous_writer_left_only_staged_backup(self):
        # Older builds could die after publishing a truncated live slot.
        staged = self.slot.with_suffix(".bak.tmp")
        for damaged in (b"", NEW[:-1], NEW[:-1] + b"!"):
            with self.subTest(size=len(damaged)):
                self.seed(damaged, None)
                staged.write_bytes(LIVE)
                self.run_child(path=self.backup)
                self.assertEqual(staged.read_bytes(), LIVE)
                self.run_child(expected=1)
                self.check_files(LIVE, LIVE)
                self.run_child()
                self.run_child(damaged, expected=-1)
                self.check_files(LIVE, LIVE)

    def test_interrupted_backup_recovery(self):
        for step in ("before-backup", "after-backup", "before-live", "after-live"):
            with self.subTest(step=step):
                self.seed(NEW[:-1], None)
                self.slot.with_suffix(".bak.tmp").write_bytes(LIVE)
                self.run_child(fault=step)
                self.run_child(expected=int(step != "after-live"))
                self.check_files(LIVE, LIVE)
                self.run_child()
                self.check_files(LIVE, LIVE)

    def test_bad_live_and_existing_backup_do_not_discard_staged_iv(self):
        previous = bytes(fixture(missions=5))
        damaged = previous[:-1]
        for backup in (fixture(missions=3), previous[:-3], PRIOR, b""):
            for first in ("recover", "guest", "write"):
                with self.subTest(backup=len(backup), first=first):
                    self.seed(damaged, backup)
                    self.slot.with_suffix(".bak.tmp").write_bytes(previous)
                    if first == "recover":
                        self.run_child(expected=1)
                    else:
                        self.run_child(damaged, expected=-1, writer=first)
                    self.check_files(previous, backup)
                    self.run_child()
                    self.check_files(previous, backup)

    def test_interrupted_restore_preserves_existing_backup(self):
        steps = ("before-rollback", "after-rollback", "fail-rollback", "sync-dir")
        for step, pending in product(steps, (False, True)):
            with self.subTest(step=step, pending=pending):
                self.seed(NEW[:-1], PRIOR)
                self.slot.with_suffix(".bak.tmp").write_bytes(LIVE)
                if pending:
                    self.slot.with_suffix(".tmp").touch()
                self.run_child(fault=step, expected=-1)
                self.run_child(expected=int(step in ("before-rollback", "fail-rollback")))
                self.check_files(LIVE, PRIOR)

    def test_failed_cleanup_cannot_promote_a_backup_prefix(self):
        prior = bytes(fixture(missions=3))
        for writer in ("write", "guest", "copy"):
            with self.subTest(writer=writer):
                self.seed(LIVE, prior)
                candidate = self.slot.with_name("candidate")
                if writer == "copy":
                    candidate.write_bytes(NEW)
                self.run_child(NEW, "torn-cleanup", -1, writer)
                candidate.unlink(missing_ok=True)
                self.assertEqual(self.slot.with_suffix(".bak.tmp").read_bytes(), LIVE[:8])
                self.run_child()
                self.run_child()
                self.check_files(LIVE, prior)

    def test_unfinished_backup_copy(self):
        for staged, pending in ((LIVE[:10], NEW), (b"", None), (NEW[:-1], None)):
            self.seed(LIVE, None)
            if pending is not None:
                self.slot.with_suffix(".tmp").write_bytes(pending)
            self.slot.with_suffix(".bak.tmp").write_bytes(staged)
            self.run_child()
            self.check_files(LIVE, None)
            self.run_child(NEW)
            self.check_files(NEW, LIVE)

    def test_pending_file_does_not_discard_the_only_complete_backup(self):
        for damaged in (None, b"", NEW[:-1], PRIOR):
            with self.subTest(live=None if damaged is None else len(damaged)):
                self.seed(damaged, None)
                self.slot.with_suffix(".tmp").touch()
                self.slot.with_suffix(".bak.tmp").write_bytes(LIVE)
                self.run_child(fault="before-backup")
                self.run_child(expected=int(damaged != PRIOR))
                self.run_child()
                self.check_files(PRIOR if damaged == PRIOR else LIVE, LIVE)

    def test_interrupted_retry_with_unfinished_sidecars(self):
        self.seed(NEW[:-1], PRIOR)
        self.slot.with_suffix(".tmp").write_bytes(NEW[:8])
        self.slot.with_suffix(".bak.tmp").write_bytes(LIVE)
        self.run_child(NEW[:8], "after-live")
        self.run_child()
        self.run_child(NEW[:9], expected=-1)
        self.check_files(NEW[:8], LIVE)

    def test_interrupted_iv_replacement_keeps_previous_opaque_slot(self):
        self.seed(PRIOR, LIVE)
        self.run_child(NEW, "after-live")
        self.run_child(NEW, "before-live")
        self.run_child()
        self.check_files(NEW, PRIOR)

    def test_uncertain_pending_files_stay_intact(self):
        pending = self.slot.with_suffix(".tmp")
        staged = self.slot.with_suffix(".bak.tmp")
        for live, backup, previous in ((b"", None, PRIOR), (NEW[:8], PRIOR, LIVE)):
            self.seed(live, backup)
            pending.touch()
            staged.write_bytes(previous)
            self.run_child(expected=-1)
            self.run_child(NEW[:9], expected=-1, writer="write")
            self.assertEqual(staged.read_bytes(), previous)
            self.assertEqual(pending.read_bytes(), b"")
            self.assertEqual(self.slot.read_bytes(), live)
            if backup is not None:
                self.assertEqual(self.backup.read_bytes(), backup)

    def test_writer_before_first_recovery(self):
        for writer in ("write", "guest"):
            with self.subTest(writer=writer):
                self.seed(NEW[:-1], None)
                self.slot.with_suffix(".bak.tmp").write_bytes(LIVE)
                self.run_child(NEW, writer=writer)
                self.check_files(NEW, LIVE)

    def test_dangling_link_is_not_a_missing_slot(self):
        self.seed(None, LIVE)
        self.slot.symlink_to("missing")
        self.run_child(expected=-1)
        self.assertEqual(self.slot.readlink(), Path("missing"))
        self.assertEqual(self.backup.read_bytes(), LIVE)

    def test_recovery_does_not_replace_an_unknown_slot(self):
        for opaque in (PRIOR, NEW[:10], fixture("TLAD - Test")[:-1]):
            with self.subTest(prefix=opaque[:40]):
                self.seed(opaque, None)
                self.slot.with_suffix(".bak.tmp").write_bytes(LIVE)
                self.run_child()
                self.check_files(opaque, LIVE)
                self.run_child()
                self.check_files(opaque, LIVE)

    def test_non_slot_can_be_empty(self):
        self.slot = self.slot.with_name("pc_settings.bin")
        self.run_child(b"")
        self.assertEqual(self.slot.read_bytes(), b"")

    def test_import_uses_iv_even_after_an_episode(self):
        for episode in ("iv", "tlad", "tbogt"):
            for staged in (False, True):
                with self.subTest(episode=episode, staged=staged):
                    self.seed(NEW[:-1] + b"\1", PRIOR if staged else LIVE)
                    if staged:
                        self.slot.with_suffix(".bak.tmp").write_bytes(LIVE)
                    self.run_child(NEW, writer="import", episode=episode)
                    self.check_files(NEW, LIVE)

    def test_import_checks_input_before_recovery(self):
        damaged = NEW[:-1]
        self.seed(damaged, PRIOR)
        staged = self.slot.with_suffix(".bak.tmp")
        staged.write_bytes(LIVE)
        for data in (b"", b"?", damaged, fixture("TLAD - Test"), fixture("TBoGT - Test"),
                     fixture(stats_size=0x1729), fixture(size=(16 << 20) + 1)):
            with self.subTest(size=len(data)):
                self.run_child(data, expected=-1, writer="import", episode="tlad")
                self.assertEqual(staged.read_bytes(), LIVE)
                self.assertEqual(self.slot.read_bytes(), damaged)
                self.assertEqual(self.backup.read_bytes(), PRIOR)

    def test_import_only_numbered_slots_within_limit(self):
        self.seed()
        for path in (self.backup, self.slot.with_name("SGTA40"), self.slot.with_name("pc_settings")):
            self.run_child(NEW, expected=-1, writer="import", path=path)
            self.check_files(LIVE, PRIOR)
        data = fixture(size=16 << 20)
        self.run_child(data, writer="import", episode="tbogt")
        self.check_files(data, LIVE)

    def test_import_into_new_and_opaque_slots(self):
        self.seed(None, None)
        self.run_child(NEW, writer="import", episode="tlad")
        self.check_files(NEW, None)
        self.seed(PRIOR, None)
        self.run_child(NEW, writer="import", episode="tbogt")
        self.check_files(NEW, PRIOR)

    def test_import_leaves_other_episodes_in_place(self):
        for suffix in ("", ".bak", ".bak.tmp", ".tmp"):
            for title in ("TLAD - Test", "TBoGT - Test"):
                with self.subTest(path=suffix, title=title):
                    self.seed()
                    path = self.slot.with_suffix(suffix)
                    data = fixture(title)
                    path.write_bytes(data)
                    self.run_child(NEW, expected=-1, writer="import", episode="tbogt")
                    self.assertEqual(path.read_bytes(), data)
                    if path not in (self.slot, self.backup):
                        path.unlink()
                    self.check_files(data if path == self.slot else LIVE,
                                     data if path == self.backup else PRIOR)

    def test_import_shares_claim_and_publication_errors(self):
        for fault in ("busy", "bad-magic", "sync-first", "fail-live", "fail-backup", "sync-dir"):
            with self.subTest(fault=fault):
                self.seed()
                self.run_child(NEW, fault, -1, "import", episode="tlad")
                if fault == "sync-dir":
                    self.check_files(NEW, LIVE)
                else:
                    self.check_files(LIVE, PRIOR)


if __name__ == "__main__":
    unittest.main()
