# Standalone checkout checks

26 December 2026 · Apple Silicon · macOS · Python 3.14.4

The [portable checks](../../tools/check.py) use only Git and the Python standard library. They cover tracked runtime sources, local links, save parsing, frame timing, shadow passes, rain and puddle traces, and CE input validation. The graphics tests run in a fresh clone.

The [NDK checks](android.txt) linked the isolated core and the full JNI bridge against an empty dispatch table. A separate [local export](aggregate.txt) reproduced all four control-flow and type metadata hashes from a private copy of PC Complete Edition 1.2.0.59. One switch reached the exporter’s 512-entry limit. Neither test runs the game.

## What failed during the transition

- The link check first stopped at a deleted setup page. The source map now links to the Android entry point directly.
- The JNI test used a configuration outside the supported CE build. Switching it to CE exposed a ThinLTO source path that only worked when CMake ran in the JNI directory. Ninja now resolves those sources from its working directory. The test links the empty dispatch table as a separate object. Both Android link checks passed on retry.

[Commands to repeat](../checks/README.md) · [Report a failure](https://github.com/LibreCityIV/LibreCityIV/issues/new?template=result.yml)
