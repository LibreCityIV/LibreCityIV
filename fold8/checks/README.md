# Checks by question

All commands run from the repository root. Start with `python3 -B tools/check.py` in a fresh clone. These tests run on synthetic inputs or compact measurements. No phone is contacted.

Staging changes to the team helper, native comparison tools, Front-Order reader or Mac experiments selects extra tests in `tools/check.py`. Changes to the checker itself and GitHub Actions runs select all four groups. Tests read the working tree. Review unstaged edits before handing off a commit.

| What do you want to check? | Command |
| --- | --- |
| [Team worktrees](../../RECOMP-PLAN.md#team) and handoffs in temporary Git repositories | `python3 -B tools/team_test.py` |
| Live visibility counts on Mac and synthetic replay | [RAGE experiments](../../tools/macos/RAGE.md) |
| Native control and variant on the same boot | [Build identity](native_identity.py) and [series eligibility](native_series.py). Run `python3 -B fold8/checks/native_identity_test.py` and `python3 -B fold8/checks/native_series_test.py` |
| Display gaps from overlapping SurfaceFlinger samples | `python3 -B fold8/checks/cadence_test.py` |
| SurfaceFlinger Queue, acquire and display fence checks | `python3 -B fold8/checks/sf_frames_test.py` |
| Scheduler split for a gap and recorded clock decisions | `python3 -B fold8/checks/deadline_runqueue_test.py` and `python3 -B fold8/checks/deadline_audit_test.py` |
| Clock decisions from synthetic events | `python3 -B fold8/checks/deadline_audit.py --decisions fold8/checks/frame_events_v1.json` |
| Save structure, titles and statistics | `python3 -B fold8/checks/iv_save_test.py` |
| Interrupted slot publication, recovery and CE classification | `python3 -B fold8/checks/save_commit_test.py` and `python3 -B fold8/checks/iv_slot_test.py` |
| Android import and export with synthetic streams, the JNI method and native writer | `python3 -B fold8/checks/audit/slots.py --cache "$WORK/app/kotlin"` after the [fixture build](../../docs/build.md) |
| Draw counts and CPU time per block | `python3 -B fold8/checks/batch_perf_test.py` |
| Totals in the published comparison | `python3 -B fold8/evidence/report.py` |
| Rain rendering and footstep ripples | `python3 -B fold8/checks/rain_paths_test.py` and `python3 -B fold8/checks/iv_ripple_draw_test.py` |
| CE files and archive validation | `python3 -B fold8/checks/assets_test.py` and `python3 -B fold8/checks/ce_test.py` |
| Can we identify four shadow passes? | `python3 -B fold8/checks/scene_passes_test.py` |
| Can queue state predict the next reader? | Run `python3 -B fold8/checks/rage_lists.py --exe "$CE"` with the local CE executable, pefile and Unicorn. [Limits](../STATUS.md#r4-list-future) |
| Can visibility reuse object preparation? | Run `python3 -B fold8/checks/rage_visibility.py --exe "$CE"` with the same local CE, pefile and Unicorn. [Limits](../STATUS.md#r4-traversal) |
| Could a later draw read a particular attachment? | [Graph reader](render_graph.py) with `--nv8 "$NV8" --lifetime DRAW SLOT "$FRAME"`. Use one completed FoldInputs frame, colour slots 0–3 or depth slot 4. A possible reader can outlive the frame. |
| Can a queued sprite use a fresh copy after Present? | [Front-Order replay](#front-order) and `python3 -B fold8/checks/copy_order_test.py` |
| Is the frame complete and comparable? | `python3 -B fold8/checks/frame_diff_test.py` |
| Can core code stay independent? | `python3 -B tools/audit/boundaries.py --check-core` |
| Full offline suite on macOS with Apple Clang | `python3 -B fold8/checks/verify.py` |
| Extra native probes and sanitizers on macOS | `python3 -B fold8/checks/verify.py --host` |

The larger suite discovers `*_test.py` in this directory. Some checks need optional tools or libraries and may skip. Keep the final test and skip counts with the host version. A simulated failure in the test log is expected for recovery cases. Use the exit code and final summary to judge the suite.

For native comparisons, [the existing contract](native_series.py) covers 100 complete display windows within a 190 s drive for `none`, `stream_wait` or `pgo`. Exit 0 means the supplied evidence is eligible for that comparison, 1 rejects it and 2 means evidence is missing. Other switches need their own activation and identity checks. Keep the full-route `21min` drive separate from [Lab repeated laps](lab_laps.md) requested with `lap21`. A short comparison cannot establish sustained performance.

To check [DirectSound playback](dma_play.c) on macOS, point `OPENAL` to an installed OpenAL Soft 1.24.3 prefix with a shared library. The loopback check runs without a sound device or game inputs.

```sh
clang -std=c17 -O2 -DGTA4_FOLD8_CE -fsanitize=address,undefined -fno-sanitize-recover=all \
  -fvisibility=hidden -Wl,-dead_strip -I"$OPENAL/include" -L"$OPENAL/lib" \
  -Wl,-rpath,"$OPENAL/lib" fold8/checks/dma_play.c -lopenal -o "$TMPDIR/dma_play"
ALSOFT_DRIVERS=null "$TMPDIR/dma_play"
```

For an archived run, pass `--p99` to `cadence.py` for nearest-rank display p99 and `--deadlines` to `deadline_runqueue.py` to separate late requests from late buffers. The latter requires a scheduler trace and trace_processor_shell. These are opt-in columns. The preceding display plus one game period is a proxy for the deadline.

The cadence reader accepts recorded layers from the original package, `.lab` and `.lab3`. Use a single exact package per comparison. The live collector still requires its configured package.

For a [21-minute drive](lab_laps.md) use `python3 -B fold8/checks/road.py --arm RUN --lap21 --process`. The archive must contain the exact five-byte `lap21` marker in `lap-request`. The first row covers all recorded windows, including an interrupted attempt. Following rows cover six windows each, with a final four in a complete series. Process samples are required at 0, 6, 12, …, 726 and 730 if reached. A stop between samples leaves CPU costs blank for both the last block and the full recording. Keep their display counts and GPU data. Use `--lap21 --windows` without `--process` for individual windows. Validate completion and route separately with `lab_laps.py`.

For drives with a process sample at **every** boundary, add `--process` to `road.py --arm RUN` or `road.py --windows --arm RUN`. Supply `pid`, `clock-tick` (device CLK_TCK) and `ticks00.txt` onwards. Each sample has an uptime line, [the process stat line](https://man7.org/linux/man-pages/man5/proc_pid_stat.5.html) and another uptime line. The reader checks process start and reports user plus system ticks, CPU ms, read widths and upper delays from the meter. A missing sample fails. A boundary delay or span discrepancy over 200 ms leaves CPU ms per display blank. These are elapsed CPU costs over bracketed reads. A display interval does not identify which frame caused the work.

The third column of SurfaceFlinger `--latency` can equal Queue while the GPU is still working. To verify it, collect `android.surfaceflinger.frame` with Perfetto. Run the two [queries](sf_frames.sql) in Trace Processor for the exact BLAST layer, exporting CSV with headers as `sf-quality` and `sf-frames.csv` beside the profile and layer histories. Run `python3 -B fold8/checks/sf_frames.py RUN --history`. Only complete, exactly matched display and acquire observations produce `acquire_split`. Other reports keep the historical field as a proxy. The history check compares the two SurfaceFlinger streams independently. `without_present_match` lists exact displays whose Queue is missing or outside the matching CPU Present. Do not assign their latency to a CPU frame using the nearest timestamp.

In the [isolated IV Lab](../STATUS.md#device-rules) with a current CE archive, `fold-profiler` records the [navigation waits](../STATUS.md#lab-nav-witness). Add an empty `fold-nav` to let the owner of the verified search lock finish its 10 ms delay early when Main needs it. Compare the same route with the marker absent. Check the activation line, owner overlap and actual display intervals. The regular package excludes this code.

On a current offline IV Lab build with Turnip and the `--game` DXVK recipe, use an empty `fold-r32` for the [exact High shadow fill](../STATUS.md#lab-clear-proof). Adding empty `fold-ps12` and `fold-z24` permits a [stencil clear](../STATUS.md#lab-z-proof) when the plane is known to be zero. Leave `fold-watch`, `fold-batch` and `fold-gpu` absent. Compare with the markers removed at restart. The two counters indicate independent operations. Only a separate comparison of populated maps and the final atlas checks pixel equality.

Build the private DXVK variant with `bash fold8/checks/vk_draw_build.sh --gpu-post "$STAGE1" "$OUT"` after preparing [native dependencies](../../docs/build.md). No game files are needed to build DXVK. The [PS12 audit](gpu_shader_post.py) can independently check the word ranges, registers and result digest using `--fxc "$FXC" --tools "$DXBC" --bin "$SPIRV"` on private inputs.

On a private `gpu-post` Lab build, `fold-gpu-trace` containing `use` enables the PS12 candidate. For image checks only, set `fold-gpu` to `post` and request each sample with an empty `fold-measure`. This leaves shadow batching off. Check the forced original, the active candidate and [all pixels](gpu_post_check.py) on the requested frames. The original `check` mode still requires four matching shadow passes per frame. Omit both measurement markers during timing.

In the [isolated IV profile](../STATUS.md#device-rules), an empty `fold-drive` requests 190 seconds. For a sustained drive, stage exactly `21min` without a newline in a temporary file and rename it into place atomically. Use a fresh process, a long enough reservation and a live safety monitor. The car follows the same route through every waypoint and wraps at the end. Check for a fresh `OK` and use `drive_path.read(path, False, sustained=True)` before summarizing. A short drive or interrupted session cannot qualify. More than 78 seconds continuously below 0.65 m/s within 2 m of the stop invalidates the run even at cycling lights. Check older logs for such stops before using them. Keep the 190-second comparison and parked controls separate.

For campaign probes, atomically stage a five-byte `fold-drive` in the [isolated IV Lab](../STATUS.md#device-rules). Each run starts in a fresh process with a disposable copy of the apartment save after the first mission, except the cold load below. Keep all other inputs and test markers out. Match the request, final phase and fresh result. Successful results begin with `OK Roman2`, then the milestone below and the observation count.

| Request | Milestone | Required observation |
| --- | --- | --- |
| `near2` | `FAIL story-withheld` | Stop east of the depot for three seconds with control, neutral P1 and no Roman2. |
| `call2` | `intro` | Approach with P1, release on takeover. Require a live script, mission flag and a second of advancing cutscene time. |
| `ride2` | `ride` | Player drives the script's taxi with Roman aboard for at least 20 m. |
| `drop2` | `drop` | Reach the marked shop and observe Roman alive on foot outside the stopped cab. |
| `pick2` | `call` | Answer a live ring with one A press and release. Require both speakers and the complete call with the original taxi stopped. |
| `fast2` | `call` | Same endpoint. Request one introductory cutscene skip. Distinguish a confirmed skip from an ignored request. |
| `warn2` | `return` | Observe both arrivals, use fresh in-game phone labels to place the warning call and verify Roman boards the same taxi again. |
| `back2` | `passed 253=2 254=F` | Follow the fresh destination to the depot. Require script exit, two missions passed, unchanged failure count F and stable player control. |
| `stat2` | `stats 253=2 254=F` | Cold load only the new slot. Match both counts and confirm a live player with control and no active mission. |

A `load-gap` records missing polls during neutral cinematics. Confirm control again before boarding and exclude the gap from smoothness claims. Completion alone cannot certify saving. Preserve the source slot and settings, verify a fresh stable autosave with [iv_save.py](iv_save.py) and match its hash before cold loading. Run [the host scenarios](lab_story_test.py) with `--chunks` and the private CE chunks to exercise the real script, blip and seat queries.

Run `python3 -B fold8/checks/roman2_scene.py DIRECTORY` on a sanitized return with `trajectory.csv`, `observations.csv` and their digests in `README.md`. The [scene selector](roman2_scene.py) finds the first descent and junction on the return to the depot. Keep partial traversals and missing observations. The frame bounds refer to game polls. Measure actual displays and confirm the save separately.

An empty `fold-park` requests the daytime control. Stage exactly `rainy` instead for the same 190 s view at 22:49 with rain. Use the same atomic rename. Require marker consumption, a fresh `OK`, verified camera, time and weather in the observations. Compare only within one scene. Both requests release the forced time and weather on exit.

The Android importer targets `SGTA400` and accepts the known main IV CE structure up to 16 MiB. It leaves unsupported imports, including recognized episode titles, outside the profile. A successful transfer does not verify the game's checksum or a cold load. Export can copy other numbered slots without interpreting the campaign. The JVM test simulates Activity ownership and session state.

Other scripts in this directory include device automation and experimental research tools. They are outside the quick checks. Review inputs and the [device rules](../STATUS.md) before running them. Never point them at your only copy of a profile.

<a id="front-order"></a>
### Front-Order replay

For the completed, de-identified [two apartment observations](../STATUS.md#lab-front-order), use `python3 -B fold8/checks/copy_order.py "$R/Front-Order/r3front02"` from the repository root. Set `R` to the authorized local research directory. Check each pair of file hashes against the accompanying README before comparing results. The observer is `a045d06`, with the Front-Order export of `actions.csv` and the seven-column `frames.csv`. The reader checks input counts and order, including queue boundaries on the last unfinished frame. It accepts no camera or failed-draw evidence.

Expect 301 target writes without a confirmed sprite in r3front01 and 678 writes with one matching sprite in r3front02. Frame 1303 requested the sprite before the write in queue 832 on frame 1304. The submission followed that write. A test restricted to requests in the current frame would miss it. The synthetic controls exercise both banks, generation reuse and a later request without a scene write. In that last case the write precedes the request, so the signed time difference is negative. A confirmed draw tells us about CPU submission only. Missing observations cannot authorize skipping a write.
