# Contributing to LibreCity IV

A useful contribution can be a failed command, a regression test, a better explanation or a change in your own fork. English and Russian are both welcome. You can start without waiting for assignment.

The [project plan](RECOMP-PLAN.md#first) lists the current priorities and what closes each task. The examples below also include experiments for later milestones.

## Try one thing

Run from the root of a Git clone with Python 3.10+ on macOS or Linux. The first command works without a phone, compiler, extra packages or game files.

```sh
python3 -B tools/check.py
```

You should see passing tests and two rows of [display timing results](fold8/evidence/README.md). [Report a result](https://github.com/LibreCityIV/LibreCityIV/issues/new?template=result.yml) with the commit, OS, Python version, command and first failure. If your setup already has a report, add new information there. A successful first run on a different platform is useful too.

| Interested in | Start with | A useful result |
| --- | --- | --- |
| Python or testing | [Save fixtures](fold8/checks/iv_save_test.py) | [Reject malformed inputs safely](https://github.com/LibreCityIV/LibreCityIV/issues/1) |
| Performance | [Frame intervals](fold8/checks/cadence_test.py) | [Report p99 without changing the default CSV](https://github.com/LibreCityIV/LibreCityIV/issues/3) |
| Graphics | [shadow passes](fold8/checks/scene_passes_test.py) | [Test ambiguous clears](https://github.com/LibreCityIV/LibreCityIV/issues/2) |
| Engine profiling | [Shadow batching](fold8/checks/batch_perf.py) | [Measure CPU time per draw saved](https://github.com/LibreCityIV/LibreCityIV/issues/4) |
| Android frame pacing | [Scheduler report](fold8/checks/deadline_runqueue.py) | [Distinguish late buffers from late presentation requests](https://github.com/LibreCityIV/LibreCityIV/issues/5) |
| Weather effects | [Footstep ripples](fold8/mods/README.md) | [Test a puddle beside a curb on a slope](https://github.com/LibreCityIV/LibreCityIV/issues/6) |
| Mod compatibility | [Rain settings](fold8/checks/rain_xml.py) | [Preserve FusionFix settings when changing rain speed](https://github.com/LibreCityIV/LibreCityIV/issues/7) |
| The feel of IV | [Describe a scene](https://github.com/LibreCityIV/LibreCityIV/issues/new?template=scene.yml) | One specific mismatch and a way to judge it in motion |
| Android or C++ | [Build instructions](docs/build.md) and [source map](ARCHITECTURE.md) | Reproduce an issue on one build with one setting changed |

[First issues](https://github.com/LibreCityIV/LibreCityIV/contribute) · [All tasks](https://github.com/LibreCityIV/LibreCityIV/issues) · [More checks](fold8/checks/README.md)

## Send a change or share a fork

1. Pick one issue or open a short proposal for a larger change. Work in a branch of your fork. A draft PR is welcome.
2. Keep stock behavior available. Edit the sources directly and add a regression test.
3. Run the relevant test and `python3 -B tools/check.py`. For runtime work, run `python3 -B fold8/checks/verify.py` on Mac. Say which checks you skipped and why. Include failed attempts that change the conclusion.
4. Explain the original problem, the smallest reproduction and how to undo the change. To share an independent fork, link a focused diff and one result in the related issue. A merge is optional.

Only submit work you can share under the [project terms](notices/README.md). Keep game files, lifted code, keys, APKs, save files, mod archives, full logs, personal paths and device identifiers private. Review generated changes yourself and describe what you actually tested.

Device tests are optional. Use a separate offline installation with copied slots. Read the [device rules](fold8/STATUS.md#device-rules) first. Do not disturb an existing installation or someone else's measurements.
