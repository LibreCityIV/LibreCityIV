# Reproducing the source checks

26 December 2026 · Apple Silicon · macOS · Python 3.14.4

The [source preparation](../../upstream/README.md) compares 98 files to locked SHA-256 values. The first local import reproduced all 98. The offline checks ran 632 tests with 13 skips and no failures. This verifies the source tree and host tests. It says nothing about display performance or the stability of a new APK.

**What failed along the way**

- A previous workspace check stopped at a missing link in a private chat export. The export is outside this project. The link check remains enabled.
- Running the complete frame reader tests before preparation needed the DXVK declarations and implementation. The quick suite now uses independent timing, save and draw-count tests. The frame reader runs after preparation.
- The initial check for absolute home paths matched the checker’s own pattern. The revised pattern passes on a clean tree. Conflicting local files, wrong output hashes and truncated edits are negative cases in [the loader tests](../../tools/base_test.py).

[Commands to repeat](../checks/README.md) · [Report a failure](https://github.com/LibreCityIV/LibreCityIV/issues/new?template=result.yml)
