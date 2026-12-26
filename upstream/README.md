# Preparing the source tree

The starting point is [haha2345/gta4-recomp at e5e53dec](https://github.com/haha2345/gta4-recomp/tree/e5e53dec5d92afdb71127cd19687c65622f50520). Thank you to the original project for the lifter, runtime, Android port and tests.

New LibreCity IV modules live in the regular source folders. Changes to base files are in [edits](edits/). The original base, its history and analysis files stay out of this repository. A fresh clone can already run [the small tests](../CONTRIBUTING.md).

## One-time setup

From the repository root with Git and Python 3.10+ on macOS or Linux, run

```sh
python3 -B tools/base.py prepare
python3 -B tools/base.py check
python3 -B fold8/checks/scene_passes_test.py
```

The first command fetches only the pinned Git revision into a temporary directory. It reads the named files, applies the edits and verifies every SHA-256 in [sources.txt](sources.txt) before writing missing files. It does not execute upstream code. Existing files with different bytes stop preparation. Move a conflicting file outside the checkout after saving your work, then rerun the command. This also applies after pulling a changed edit.

For offline setup use `python3 -B tools/base.py prepare --from-repo /path/to/gta4-recomp` with a local Git repository containing that exact commit. Uncommitted files in that repository are ignored. The check command is always offline.

## Editing the base

Imported files are ignored by Git. Edit them normally, then export **each changed path** before you switch branches or run the full suite. For example, after changing the local JNI bridge, run

```sh
python3 -B tools/base.py export android/app/src/main/cpp/jni_bridge.cpp
python3 -B tools/base.py check
git diff -- upstream
```

Export accepts the same `--from-repo` option and requires a system `diff` with `-n`. The edit format is RCS line commands with inserted text. Deleted lines and surrounding source are omitted. Some files moved or split during development. A third manifest column identifies their source. [The helper](../tools/base.py) aligns the indentation of moved blocks before applying edits. The locked hash describes the complete local result.

Review and stage only relevant edits, their hashes and your own files. Never force-add ignored sources. Test a new checkout before opening a PR. Avoid pasting upstream implementations into new files.

## Attribution and scope

The pinned repository has no explicit license file. See [GitHub's licensing guidance](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository). The [LibreCity IV license](../LICENSE) applies only to original contributions. It grants no rights to the base, assembled runtime, GTA IV, generated game code or third-party components. Check their terms independently before redistributing anything.

Local Android build changes include patches for [libadrenotools](../notices/libadrenotools.txt), [liblinkernsbypass](../notices/liblinkernsbypass.txt) and [DXVK](../notices/dxvk.txt). These are LibreCity IV modifications. [Dependency revisions](../fold8/checks/android_sources.txt) and [Kotlin inputs](../fold8/checks/apk_jars.txt) are pinned separately. Credit also goes to [pcrecomp](https://github.com/sp00nznet/pcrecomp) for the x86 lifter tooling.
