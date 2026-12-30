# LibreCity IV

Work at the repository root with Python 3.10+. Start with `python3 -B tools/team.py brief` for the [current decision](RECOMP-PLAN.md#first), [owners](RECOMP-PLAN.md#team) and [log](fold8/STATUS.md) entry points. Read relevant evidence by anchor, e.g. `python3 -B tools/team.py brief lab-road-passes`. For a newer Core revision use `python3 -B tools/team.py brief --at <commit>` without switching branches. [Code map](ARCHITECTURE.md) · [Checks](fold8/checks/README.md) · [Acceptance](RECOMP-PLAN.md#sustained).

- Confirm the worktree, branch, shared base and one writer per file. Use `python3 -B tools/team.py status` only in helper-created rounds. Never edit another chat’s checkout.
- Run `python3 -B tools/check.py` before changes, then targeted checks and the quick suite on the staged files. Run `python3 -B fold8/checks/verify.py` on a prepared Mac. Report failures and skips. Keep private inputs, binaries, generated game code, saves, keys, traces and builds outside Git. Work locally. No publication.
- [Question the mechanism](RECOMP-PLAN.md#learn). Check upstream, alternatives and existing tests. Prefer a small reversible comparison that changes a decision. Hand off the tested commit, evidence, uncertainty and rollback once. Core updates the log after a series and the plan when decisions change.
- Keep FoldDepth, FoldBatch and FoldProfiler open to review. Use FoldInputs for diagnostics. Revisit FoldPipeline only after measured blocking misses.
- Only Core operates a device, with current authorization, exclusive access, [device rules](fold8/STATUS.md#device-rules) and [both guards](fold8/STATUS.md#lab-guard). No operator handoff during a test. Preserve the owner’s data, original settings, saves and reference 150.
