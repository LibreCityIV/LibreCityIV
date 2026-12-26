# Reproducing the source checks

26 December 2026 · Apple Silicon · macOS · Python 3.14.4

The [source preparation](../../upstream/README.md) compares 98 files to locked SHA-256 values. The first local import reproduced all 98. The offline checks ran 632 tests with 13 skips and no failures. This verifies the source tree and host tests. It says nothing about display performance or the stability of a new APK.

A second, clean checkout of [the first public snapshot](https://github.com/LibreCityIV/LibreCityIV/commit/bf9aec5973f45193b5990d9825bfd0f813eebdda) passed the portable tests before preparation. After fetching the pinned base from GitHub it passed 5 scene tests, 9 frame-reader tests and the extended macOS suite. The first native run skipped the Vulkan probe because the headers were missing. Repeating with `VULKAN_HEADERS` set to the include directory from the [pinned headers](../checks/android_sources.txt) passed all eight synthetic extension lists. The Python suite still skipped 13 tests requiring additional inputs or tools. [GitHub Actions on Linux](https://github.com/LibreCityIV/LibreCityIV/actions/runs/51870929005) also passed the portable and graphics checks.

**What failed along the way**

- A previous workspace check stopped at a missing link in a private chat export. The export is outside this project. The link check remains enabled.
- Running the complete frame reader tests before preparation needed the DXVK declarations and implementation. The quick suite now uses independent timing, save and draw-count tests. The frame reader runs after preparation.
- The initial check for absolute home paths matched the checker’s own pattern. The revised pattern passes on a clean tree. Conflicting local files, wrong output hashes and truncated edits are negative cases in [the loader tests](../../tools/base_test.py).

[Commands to repeat](../checks/README.md) · [Report a failure](https://github.com/LibreCityIV/LibreCityIV/issues/new?template=result.yml)
