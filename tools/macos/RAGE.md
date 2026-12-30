# Mac experiments for RAGE

Give each technical owner a separate build, configuration, isolated game tree and runs directory. RAGE owns the engine experiment. Other owners can run their own diagnostics. Only Core operates the phone. Keep private inputs, builds, profiles and captures outside Git.

## Scheduling across checkouts

The regular launcher and existing scripts keep exclusive access. An instrumented build accepts an explicit unattended request through `rage_run.py`.

| Argument | Session |
| --- | --- |
| Omitted | Existing exclusive behaviour. Fail immediately if busy. |
| `--sessions 1` | Queue for exclusive access. Use for timing, reference comparisons and reproducing a failure. |
| `--sessions 2` to `--sessions 4` | Queue for a shared diagnostic. Use the capacity verified on this Mac. |

Use the team launcher for the current local limit. Choose a lower limit or exclusive access if increasing contention changes a result. Test a new capacity by repeating the same verified scene on independent profiles. Compare actual overlap using `host_ms` from the same boot, scene triggers, observer coverage, total elapsed time, memory pressure and driver health. A queue of processes alone does not demonstrate simultaneous scene progress.

With an explicit session count the host disables physical controllers including hotplug. Guest input injection remains available. Manual input, watches and video stay exclusive. The supervisor gives admission a separate `--wait` budget (600 seconds by default). Run time starts on admission. Cancel with the stop command for this profile even when waiting. A second supervisor using the same profile fails immediately.

The [host](../../host_pc/visual/session_lock.h) shares the original per-user lock only for unattended diagnostics. A gate serializes admission, so a waiting exclusive job that holds the gate drains earlier jobs. Numbered locks bound concurrency. Each admitted process blocks higher slots above its requested capacity until exit. The kernel releases all locks on exit. Never delete a lock file to resolve contention.

The reader checks the host receipt, physical input mode and slot range and includes the requested capacity in the input signature. A configured `dxvk` path also contributes its library digest. Verify actual library loading when changing builds. A shared receipt records permission to overlap. It cannot certify any timing comparison. Use `tools/macos/check_d3d9.sh --logical` to test the Apple DXVK addressing fix against the local Vulkan loader and ICD before a series. A device loss invalidates the take.

## First experiment

Can an object use the same corner preparation more than once during a single visibility visit? A synthetic CE fixture can force three preparations with different decisions. Measure the opportunity in a running scene before implementing a cache. Retain the original path if the measured work does not repeat.

Use an Apple Silicon Mac, Python 3.11+, CMake, Ninja, Apple Clang and an existing [Mac host](build_visual.sh) dependency set. Supply a checked CE translation, an isolated installation, a disposable trial slot, an isolated support directory and a local Vulkan loader with MoltenVK. Keep FFmpeg and ffprobe on PATH for the existing bench checks. The technical runner never records video.

From the repository root, use new external paths for the build, private APFS workspace and configuration.

```sh
umask 077
PYTHON=python3 bash tools/macos/build_visual.sh --out "$OUT" --lift "$LIFT" \
    --deps "$DEPS" --prefix "$PREFIX" --visibility --jobs 3
python3 -B tools/macos/bench.py --config "$PROFILE" setup \
    --host "$OUT/build/mac_visual" --game "$GAME" --slot "$SLOT" \
    --support "$SUPPORT" --vk "$VK" --out "$NEW"
```

Setup clones the installation using APFS. Each take gets its own files and a copy of the slot. For a host-only edit reuse `--archive "$OUT/lift/libgta4lifted.a"` in place of `--lift` with the same hook inventory. For changed CE hooks rebuild from the translation. A regular host uses ten wrappers. The visibility build adds two. Use another output directory and omit `--visibility` for the regular build.

## Run and replay

```sh
set -e
TAKE=$(python3 -B tools/macos/rage_run.py --config "$PROFILE" --case wheel --stride 1)
CONTROL=$(python3 -B tools/macos/rage_run.py --config "$PROFILE" --case wheel --stride 0)
python3 -B tools/macos/rage_report.py "$TAKE" --control "$CONTROL"
```

The runner prints the take directory when it starts. Wait for success before reading it. Use `python3 -B tools/macos/bench.py --config "$PROFILE" stop` from another terminal to cancel the active take. The default timeout is 300 seconds. A failed or interrupted take cannot supply evidence.

* `transition` uses the 42-second road scene. `wheel` requires observed vehicle contact. Both use the stock A recipe. The reader rechecks file digests, scene events, completion and interval accounting. Omit `--control` for a single take.
* `--stride 1` selects every outer visit. Values 16 (default) and 64 sample about one visit in that many using a deterministic per-thread sequence. Zero disables observation in the same binary. A paired report requires matching input signatures and observed display requests. It tests activation and scene coverage. CPU Present intervals cannot establish physical display cadence, pixel equivalence, time saved or Fold8 acceptance.
* Only intervals strictly inside the verified scene count. `sampled` includes rejected visits. The six disjoint rejection counters cover unknown callers, nested visits, boundary crossings, unexpected inner calls, unreadable memory and changes to the CPU context or owner stamp. Out-of-scope inner calls are separate.
* One scope is one invocation of `01478680` on one thread. A and B refer to its two call sites. `entry_zero/one/multiple` count visits with 0, 1 or 2+ entries to `014934E0`, including empty banks. The initial format lacks these three fields. `zero/one/multiple` count visits with 0, 1 or 2+ nonempty preparations. `empty` counts calls. Distinct visits can refer to the same entity.
* `same` compares 18 bitwise XYZ words on adjacent nonempty preparations. `same_pad` also requires the separate aligned stack word to match. Neither implies identical visibility decisions. No addresses, geometry values or identifiers enter the CSV. Keep raw logs private.

## Checks

```sh
python3 -B tools/macos/rage_run_test.py
python3 -B tools/macos/rage_report_test.py
python3 -B tools/macos/scenes_test.py
python3 -B tools/macos/session_test.py
T=$(mktemp -d)
clang -std=c11 -DGTA4_MAC_VISUAL=1 -DGTA4_FOLD8_CE=1 -I"$PREFIX/include/SDL2" \
    -O1 -fsanitize=address,undefined -fno-sanitize-recover=all tools/macos/pad_test.c \
    -L"$PREFIX/lib" -Wl,-rpath,"$PREFIX/lib" -lSDL2 -framework Foundation -o "$T/pad"
"$T/pad"
clang -std=c11 -DGTA4_FOLD8_CE=1 -Iruntime/core -O1 -fsanitize=address,undefined \
    -fno-sanitize-recover=all tools/macos/visibility_test.c -o "$T/visibility"
"$T/visibility"
bash tools/macos/lift_test.sh "$OUT/lift/libgta4lifted.a"
```

Use the [native fixture](visibility_test.c) to test positive and negative examples before a live run. It compares all mock CPU and memory bytes against direct calls. For a new experiment use an independent host and profile, preserve the original control and record a rejection condition before collecting data.
