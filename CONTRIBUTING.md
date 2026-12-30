# Contributing to LibreCity IV

A useful contribution can be a failed command, a regression test, a better explanation or a change in your own fork. English and Russian are both welcome. You can start without waiting for assignment.

The [current milestone](RECOMP-PLAN.md#first) compares sustained performance in the original campaign. Use the [M1 control](fold8/STATUS.md#lab-control) to judge new results. Check [open pull requests](https://github.com/LibreCityIV/LibreCityIV/pulls) and the existing tests before starting a change.

## Project updates

Put short, player-facing changes in [the changelog](CHANGELOG.md). Keep measurements in the [test log](fold8/STATUS.md). When a milestone changes, edit the feature list and roadmap in [English](README.md) and [Russian](docs/ru.md), then run `python3 -B tools/check.py --sync-overview` to refresh both homepages.

## Try one thing

Run from the root of a Git clone with Python 3.10+ on macOS or Linux. The first command works without a phone, compiler, extra packages or game files.

```sh
python3 -B tools/check.py
```

You should see passing tests, two [pairs of repeat drives](fold8/evidence/README.md#repeats) and the [historical comparison with Reference 150](fold8/evidence/README.md#reference). [Report a result](https://github.com/LibreCityIV/LibreCityIV/issues/new?template=result.yml) with the commit, OS, Python version, command and first failure. If your setup already has a report, add new information there. A successful first run on a different platform is useful too.

## Reproduce a result

| Question | Command from the repository root | What to check |
| --- | --- | --- |
| Can 30 FPS hide uneven frames? | `python3 -B fold8/evidence/report.py --lab` | Compare the denominators and gap counts within [each pair](fold8/evidence/README.md#repeats). Keep incomplete and unmatched runs visible. |
| Did the buffer arrive late? | `python3 -B fold8/checks/sf_frames_test.py` | Try a missing Acquire event. Avoid treating Queue as evidence of buffer readiness. |
| Can the reader reject a bad save? | `python3 -B fold8/checks/iv_save_test.py` | Test synthetic files and standard input. Check exit status, output and the original bytes. |
| Are the package contents identical? | `python3 -B fold8/checks/fixture_match_test.py` | Change a synthetic payload file independently of the signing data. |
| Does the last good save survive a failed retry? | `python3 -B fold8/checks/save_commit_test.py` | With Clang on Mac or Linux, exercise [the recovery cases](fold8/STATUS.md#lab-save-retry) on synthetic slots. |

## Report an Android ARM64 result

Reports from other phones and tablets help establish compatibility. Start with the [current driver requirements](docs/build.md#android-target) and [device rules](fold8/STATUS.md#device-rules). Include the device model, GPU, Android version, Vulkan driver, resolution and refresh rate. Give the first failed step or the furthest point you verified, such as a visible menu, responsive driving or a successful cold load.

For performance comparisons, run an unchanged control twice on the same device before trying a variant. Include the APK identifier, Clip Capture state, camera, route, starting temperature, measured duration and reason for each stop. Report a freeze even if the frame log ends early.

[Shadow batching](https://github.com/LibreCityIV/LibreCityIV/issues/4) is a separate profiling question. [Motion & Physics](fold8/evidence/motion.md) is independent research on Mac. Leave [optional effects](fold8/mods/README.md) out of campaign measurements.

[First issues](https://github.com/LibreCityIV/LibreCityIV/contribute) · [All tasks](https://github.com/LibreCityIV/LibreCityIV/issues) · [More checks](fold8/checks/README.md)

## Send a change or share a fork

1. Pick one issue or open a short proposal for a larger change. Work in a branch of your fork. A draft PR is welcome.
2. Keep stock behavior available. Edit the sources directly and add a regression test.
3. Run the relevant test and `python3 -B tools/check.py`. For runtime work, run `python3 -B fold8/checks/verify.py` on Mac. Say which checks you skipped and why. Include failed attempts that change the conclusion.
4. Explain the original problem, the smallest reproduction and how to undo the change. To share an independent fork, link a focused diff and one result in the related issue. A merge is optional.

Only submit work you can share under the [project terms](notices/README.md). Keep game files, lifted code, keys, APKs, save files, mod archives, full logs, personal paths and device identifiers private. Review generated changes yourself and describe what you actually tested.

Device tests are optional. Use a separate offline installation with copied slots. Read the [device rules](fold8/STATUS.md#device-rules) first. Do not disturb an existing installation or someone else's measurements.
