# LibreCity IV

Read [the roadmap](RECOMP-PLAN.md) and [the log](fold8/STATUS.md) first. The repository root is the working directory. [Source map](ARCHITECTURE.md) · [Tests](fold8/checks/README.md) · [Design](ENGINE-PLAN.md).

- Check the current tree, related projects, issues and existing tests before designing a change. Verify applicability with a small experiment. Choose one observable result and automate risky or repetitive checks.
- For Motion & Physics including melee, apply the [reuse review](docs/immersion-plan.ru.md#reuse) before every technical decision. Check native IV, existing tools and upstream solutions first. Record the remaining gap before adding a solver or fixture.
- For every development choice, prefer the largest difference a player can feel for the least work. Compare proven approaches in IV, V, other games, engines and mods by player impact, effort, ARM64 cost and integration risk. IV is the starting point. Change source, rules or whole subsystems when the benefit warrants the cost. Preserve IV's character and atmosphere, keep a clean IV comparison and respect Core's parallel ownership.
- Start with `python3 -B tools/check.py`. Edit the tracked sources directly. Never add game inputs, EXEs, generated game code, saves, keys, personal data or build output to Git.
- Keep FoldDepth, FoldBatch, FoldProfiler and FoldInputs in scope. FoldInputs is for diagnosing frames. Consider FoldPipeline only after measurements justify it. Changes to style and handling stay optional.
- Before any phone work follow [device rules](fold8/STATUS.md). Check other sessions and owner activity. Use an isolated offline installation, natural cooling and copied slots. Keep reference build 150 and user settings intact.
- Run targeted tests and `python3 -B fold8/checks/verify.py` on a prepared Mac. Report unavailable checks and skips. After each measurement series update the log with evidence, failures and next question. Distinguish reference 150, host checks, earlier APKs and actual runs of this revision.
