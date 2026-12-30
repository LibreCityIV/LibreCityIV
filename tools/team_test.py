"""Exercise the local team commands only in disposable Git repositories."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class TeamTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.src, self.team = self.root / "source", self.root / "m0a"
        self.src.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0")
        self.git(self.src, "init", "-q")
        self.git(self.src, "config", "user.name", "Local Test")
        self.git(self.src, "config", "user.email", "test@example.invalid")
        (self.src / "tools").mkdir()
        shutil.copyfile(Path(__file__).with_name("team.py"), self.src / "tools/team.py")
        (self.src / "AGENTS.md").write_text("baseline\n")
        self.git(self.src, "add", "tools/team.py", "AGENTS.md")
        self.git(self.src, "commit", "-qm", "base")
        self.base = self.git(self.src, "rev-parse", "HEAD")

    def git(self, cwd, *args):
        return subprocess.check_output(["git", *args], cwd=cwd, env=self.env, text=True).strip()

    def cli(self, cwd, *args, code=0):
        job = subprocess.run([sys.executable, "-B", "tools/team.py", *args], cwd=cwd,
                             text=True, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(job.returncode, code, job.stdout)
        return job.stdout

    def change(self, path, filename, data="updated"):
        (path / filename).write_text(data)
        self.git(path, "add", filename)
        self.git(path, "commit", "-qm", "change")
        return self.git(path, "rev-parse", "HEAD")

    def test_brief_sections_from_one_revision(self):
        log = self.src / "fold8"
        log.mkdir()
        self.change(self.src, "RECOMP-PLAN.md",
                    '<a id="team"></a>\nroles\n<a id="first"></a>\nobjective\n')
        sha = self.change(self.src, "fold8/STATUS.md",
                          '<a id="trial"></a>\nresult\n<a id="other"></a>\nextra\n')
        self.change(self.src, "fold8/STATUS.md", '<a id="trial"></a>\nrevised\n')
        start = self.cli(self.src, "brief")
        self.assertLess(start.index("objective"), start.index("roles"))
        self.assertNotIn("revised", start)
        self.assertIn("revised", self.cli(self.src, "brief", "trial"))
        excerpt = self.cli(self.src, "brief", "--at", sha, "trial", "trial", "first")
        self.assertEqual(excerpt.count("result"), 1)
        self.assertNotIn("extra", excerpt)
        self.assertNotIn("revised", excerpt)
        self.assertIn("Unknown section", self.cli(self.src, "brief", "missing", code=2))
        (log / "STATUS.md").write_text('<a id="first"></a>\nwrong\n')
        self.assertIn("Ambiguous", self.cli(self.src, "brief", code=2))

    def test_round_context_tracks_core_without_changing_worker(self):
        (self.src / "fold8").mkdir()
        plan = '<a id="first"></a>\n{}\n<a id="team"></a>\nowners\n'
        log = '<a id="trial"></a>\n{}\n'
        self.change(self.src, "RECOMP-PLAN.md", plan.format("old priority"))
        base = self.change(self.src, "fold8/STATUS.md", log.format("old evidence"))
        self.git(self.src, "checkout", "-qb", "team/demo/core")
        self.change(self.src, "RECOMP-PLAN.md", plan.format("new priority"))
        core = self.change(self.src, "fold8/STATUS.md", log.format("new evidence"))
        self.git(self.src, "branch", "experiments/iv-demo-check", base)
        self.git(self.src, "branch", "experiments/iv-else-check", core)
        self.git(self.src, "config", "--local", "librecity.research", "demo-data")
        self.git(self.src, "checkout", "-qb", "team/demo/rage", base)
        (self.src / "RECOMP-PLAN.md").write_text(plan.format("local edit"))
        state = self.git(self.src, "status", "--short", "--branch")
        result = self.cli(self.src, "brief")
        for expected in (base, core, "new priority", "iv-demo-check", "demo-data"):
            self.assertIn(expected, result)
        for other in ("iv-else-check", "local edit", "old priority"):
            self.assertNotIn(other, result)
        self.assertIn("new evidence", self.cli(self.src, "brief", "trial"))
        self.assertIn("old priority", self.cli(self.src, "brief", "--at", base))
        self.assertIn("local edit", self.cli(self.src, "brief", "--local"))
        self.cli(self.src, "brief", "--at", base, "--local", code=2)
        self.assertEqual(self.git(self.src, "status", "--short", "--branch"), state)
        self.assertEqual(self.git(self.src, "rev-parse", "HEAD"), base)
        self.git(self.src, "branch", "team/r4/core", core)
        for branch in ("team/demo/graphics-ps3", "team/demo/benchmarks", "team/r4/scenarios",
                       "team/r4/scenarios-road", "experiments/iv-r4-geometry"):
            with self.subTest(branch=branch):
                self.git(self.src, "checkout", "-qb", branch)
                self.assertIn("new priority", self.cli(self.src, "brief"))
        self.git(self.src, "checkout", "-qb", "experiments/iv-unrelated")
        self.assertIn("local edit", self.cli(self.src, "brief"))

    def test_missing_round_does_not_silently_read_old_plan(self):
        self.git(self.src, "checkout", "-qb", "team/r1/graphics")
        self.git(self.src, "branch", "team/r2/core")
        self.assertIn("Missing round Core", self.cli(self.src, "brief", code=2))

    def test_preview_and_start_guards(self):
        self.cli(self.src, "start", self.team)
        self.assertFalse(self.team.exists())
        self.cli(self.src, "start", self.src / "nested", "--apply", code=2)
        (self.src / "new").write_text("uncommitted")
        self.assertIn("local changes", self.cli(self.src, "start", self.team, "--apply", code=2))
        self.assertFalse(self.team.exists())
        self.assertEqual(self.git(self.src, "show", "HEAD:AGENTS.md"), "baseline")
        self.assertEqual(self.git(self.src, "branch", "--list", "team/*"), "")

    def test_three_roles_and_review(self):
        self.cli(self.src, "start", self.team, "--agents", "3", "--apply")
        self.assertFalse((self.team / "performance").exists())
        core, runtime = self.team / "core", self.team / "runtime"
        self.assertEqual(self.git(core, "rev-parse", "HEAD"), self.base)
        self.cli(runtime, "note", "--submit", "no commits", code=2)
        self.cli(runtime, "note", "continue with boundary test")
        self.assertIn("boundary test", self.cli(core, "status"))
        head = self.change(runtime, "test.c")
        self.cli(runtime, "note", "--submit", "tested change")
        self.assertIn(head + "  REVIEW", self.cli(core, "status"))
        (runtime / "next.c").touch()
        self.assertIn("stale", self.cli(core, "status"))
        self.cli(runtime, "note", "--submit", "dirty", code=2)
        self.change(runtime, "next.c")
        self.assertIn("UNSUBMITTED", self.cli(core, "status"))
        self.git(core, "merge", "--no-ff", "-qm", "accept exact head", head)
        self.assertIn("UNSUBMITTED", self.cli(core, "status"))
        self.git(core, "merge", "--no-ff", "-qm", "second", self.git(runtime, "rev-parse", "HEAD"))
        self.assertIn("ANCESTOR", self.cli(core, "status"))
        self.assertEqual(self.git(self.src, "rev-parse", "HEAD"), self.base)

    def test_four_roles_collisions_and_wrong_owner(self):
        self.git(self.src, "checkout", "--detach", "-q")
        self.cli(self.src, "start", self.team, "--apply")
        self.cli(self.src, "start", self.team, "--apply", code=2)
        runtime, perf = self.team / "runtime", self.team / "performance"
        self.change(runtime, "shared.py")
        (perf / "shared.py").write_text("parallel edit")
        self.assertIn("overlap runtime / performance", self.cli(self.src, "status", self.team, code=1))
        self.change(runtime, "AGENTS.md")
        self.assertIn("owner mismatch", self.cli(runtime, "status", code=1))
        self.assertIn("another role", self.cli(runtime, "note", "--submit", "wrong", code=2))
        self.git(runtime, "checkout", "--detach", "-q")
        self.assertIn("Wrong branch", self.cli(perf, "status", code=2))

    def test_five_roles_and_benchmark_handoff(self):
        self.cli(self.src, "start", self.team, "--agents", "5", "--apply")
        bench, perf = self.team / "benchmarks", self.team / "performance"
        self.assertEqual(self.git(bench, "rev-parse", "HEAD"), self.base)
        head = self.change(bench, "scene.c")
        self.cli(bench, "note", "--submit", "verified collision and control")
        self.assertIn(head + "  REVIEW", self.cli(perf, "status"))
        (perf / "scene.c").touch()
        self.assertIn("overlap performance / benchmarks", self.cli(bench, "status", code=1))

    def test_six_roles_split_handoffs_and_shared_boundaries(self):
        help_text = self.cli(self.src, "start", "--help")
        for name in ("benchmarks", "rage", "scenarios"):
            self.assertIn(name, help_text)
        preview = self.cli(self.src, "start", self.team, "--agents", "6")
        self.assertNotIn("benchmarks", preview)
        self.assertFalse(self.team.exists())
        self.cli(self.src, "start", self.team, "--agents", "6", "--apply")
        roles = ("core", "runtime", "graphics", "performance", "rage", "scenarios")
        for role in roles:
            self.assertIn("team/m0a/" + role, preview)
            self.assertEqual(self.git(self.team / role, "rev-parse", "HEAD"), self.base)
        rage, scenarios = self.team / "rage", self.team / "scenarios"
        heads = []
        for worker, filename in ((rage, "event.c"), (scenarios, "replay.py")):
            heads.append(self.change(worker, filename))
            self.cli(worker, "note", "--submit", "verified " + filename)
        board = self.cli(self.src, "status", self.team)
        for head in heads:
            self.assertIn(head + "  REVIEW", board)
        (scenarios / "event.c").touch()
        self.assertIn("overlap rage / scenarios", self.cli(rage, "status", code=1))
        (scenarios / "event.c").unlink()
        for worker in (rage, scenarios):
            self.change(worker, "AGENTS.md")
            self.assertIn("another role", self.cli(worker, "note", "--submit", "wrong", code=2))

    def test_partial_round_is_visible_and_left_intact(self):
        self.cli(self.src, "start", self.team, "--apply")
        self.git(self.src, "worktree", "remove", self.team / "graphics")
        self.assertIn("graphics MISSING", self.cli(self.src, "status", self.team, code=2))
        self.assertEqual(self.git(self.team / "core", "rev-parse", "HEAD"), self.base)
        self.assertEqual(self.git(self.src, "rev-parse", "team/m0a/graphics"), self.base)

    def test_overlap_clears_after_accepting_prerequisite(self):
        self.cli(self.src, "start", self.team, "--apply")
        core, graphics = self.team / "core", self.team / "graphics"
        head = self.change(core, "event.h")
        (graphics / "event.h").write_text("draft")
        self.assertIn("overlap core / graphics", self.cli(core, "status", code=1))
        (graphics / "event.h").unlink()
        self.git(graphics, "merge", "--ff-only", "-q", head)
        self.change(graphics, "event.h", "final")
        self.cli(graphics, "note", "--submit", "verified against core")
        self.assertIn("REVIEW", self.cli(core, "status"))
        self.cli(graphics, "note", "withdraw for another check")
        self.assertIn("UNSUBMITTED", self.cli(core, "status"))
        (self.team / "graphics.json").write_text("[]")
        self.assertIn("Invalid note", self.cli(core, "status", code=2))


if __name__ == "__main__":
    unittest.main()
