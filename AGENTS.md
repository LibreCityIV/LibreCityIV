# LibreCity IV

Read [the roadmap](RECOMP-PLAN.md) and [the log](fold8/STATUS.md) first. The repository root is the working directory. [Source map](ARCHITECTURE.md) · [Tests](fold8/checks/README.md) · [Design](ENGINE-PLAN.md).

- Check the current tree, relevant upstream changes, forks, issues and existing tests before designing a change. Verify applicability with a small experiment. Choose one observable result and automate risky or repetitive checks.
- Start with `python3 -B tools/check.py`. For the complete source tree follow [upstream setup](upstream/README.md). Imported files are ignored. Export their edits explicitly. Never add upstream files, game inputs, EXEs, generated game code, saves, keys, personal data or build output to Git.
- Keep FoldDepth, FoldBatch, FoldProfiler and FoldInputs in scope. FoldInputs is for diagnosing frames. Consider FoldPipeline only after measurements justify it. Changes to style and handling stay optional.
- Before any phone work follow [device rules](fold8/STATUS.md). Check other sessions and owner activity. Use an isolated offline installation, natural cooling and copied slots. Keep reference build 150 and user settings intact.
- Run targeted tests and `python3 -B fold8/checks/verify.py` on a prepared Mac. Report unavailable checks and skips. After each measurement series update the log with evidence, failures and next question. Distinguish reference 150, host checks, earlier APKs and actual runs of this revision.
