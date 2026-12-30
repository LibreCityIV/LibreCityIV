# Checks by question

All commands run from the repository root. Start with `python3 -B tools/check.py` in a fresh clone. These tests run on synthetic inputs or compact measurements. No phone is contacted.

| What do you want to check? | Command |
| --- | --- |
| [Team worktrees](../../RECOMP-PLAN.md#team) and handoffs in temporary Git repositories | `python3 -B tools/team_test.py` |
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
| Do the leg lock and unarmed response preserve lengths, contact and timing? | `python3 -B fold8/checks/motion_lab_test.py` (C++17). [Controls and labelled input](../../tools/motion/README.md) |
| Which model gait or stance would a loose update change? | [`roster.py --gaits`](../../tools/motion/README.md#gaits) compares each overlay separately. `motion_lab_test.py` covers partial updates with synthetic data. |
| Do translated CE melee, strafe, turn, shove, camera, event and footstep calls match x86? | Optional [private PC controls](../../tools/motion/README.md#ce-melee) using `motion_ce.py`, a verified local executable and an isolated translation |
| Does a pedestrian step lose its clip at a sector boundary? | Optional [stock and experimental CE comparison](../../tools/motion/README.md#ce-step) with `motion_avoid.py`. |
| Which contact makes it into the damage queue? | Optional [CE limb sweeps and GJK](../../tools/motion/README.md#ce-hit) with a single synthetic target, two moving parts and an optional isolated ARM64 comparison |
| Can a shoulder withdraw from a wall and then make fresh contact? | [Recovery controls](../../tools/motion/README.md#recovery) cover path grouping, initial overlap in CE and fallback on an unknown reply |
| Does the player dodge use the intended edge without changing other actions? | [Motion Lab build pair, synthetic ring and CE action comparison](../../tools/motion/README.md#dodge) |
| When can a gang opponent guard a punch? | [Guard variants, guest path, rollback and pre-contact choices](../../tools/motion/README.md#high-guard). The portable fixtures use invented rows. |
| Does a mod change the guard, defender response, attacker follow-up or counter with identical combat inputs? | Optional [Delirium comparison](../../tools/motion/README.md#reference) with `--responses`. [Controller and reply checks](../../docs/motion-input.ru.md#compare). [CE decision and follow-up checks](../../docs/motion-guard.ru.md) |
| Can IV update a melee reaction in the starting tick without restarting it? | Optional [CE task check](../../tools/motion/README.md#ce-reaction) with synthetic head, neck and target loss |
| Can IV move the joint used to test a counter after placing the feet? | Optional [CE support, edge and height controls](../../tools/motion/README.md#ce-support) on Mac with synthetic planes or two boxes |
| Foot roll, shoulder clearance and a sloped curb | `python3 -B fold8/checks/contact_probes_test.py` (Clang for the two C probes). [Measurements](../../docs/motion-and-atmosphere.ru.md#probes) |
| Can we distinguish a rotated prop from rounding or a missing definition? | `python3 -B fold8/checks/fragment_survey_test.py` (synthetic). [Optional read-only comparison of loose IV maps](../../docs/mods-and-destruction.ru.md#repeat) |
| Does CE release a part but keep the support solid? | Optional [impulse, segment and damage comparison](../../tools/motion/README.md#ce-fragments) in `motion_fragment.py`. [Effect binding survey](../../docs/motion-fragments.ru.md#effects) with pinned Sollumz. | [Melee, two parts and an intact obstruction](../../docs/motion-objects.ru.md#contact).
| CE files and archive validation | `python3 -B fold8/checks/assets_test.py` and `python3 -B fold8/checks/ce_test.py` |
| Can we identify four shadow passes? | `python3 -B fold8/checks/scene_passes_test.py` |
| Is the frame complete and comparable? | `python3 -B fold8/checks/frame_diff_test.py` |
| Can core code stay independent? | `python3 -B tools/audit/boundaries.py --check-core` |
| Full offline suite on macOS with Apple Clang | `python3 -B fold8/checks/verify.py` |
| Extra native probes and sanitizers on macOS | `python3 -B fold8/checks/verify.py --host` |

The larger suite discovers `*_test.py` in this directory. Some checks need optional tools or libraries and may skip. Keep the final test and skip counts with the host version. A simulated failure in the test log is expected for recovery cases. Use the exit code and final summary to judge the suite.

To check [DirectSound playback](dma_play.c) on macOS, point `OPENAL` to an installed OpenAL Soft 1.24.3 prefix with a shared library. The loopback check runs without a sound device or game inputs.

```sh
clang -std=c17 -O2 -DGTA4_FOLD8_CE -fsanitize=address,undefined -fno-sanitize-recover=all \
  -fvisibility=hidden -Wl,-dead_strip -I"$OPENAL/include" -L"$OPENAL/lib" \
  -Wl,-rpath,"$OPENAL/lib" fold8/checks/dma_play.c -lopenal -o "$TMPDIR/dma_play"
ALSOFT_DRIVERS=null "$TMPDIR/dma_play"
```

For an archived run, pass `--p99` to `cadence.py` for nearest-rank display p99 and `--deadlines` to `deadline_runqueue.py` to separate late requests from late buffers. The latter requires a scheduler trace and trace_processor_shell. These are opt-in columns. The preceding display plus one game period is a proxy for the deadline.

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

An empty `fold-park` requests the daytime control. Stage exactly `rainy` instead for the same 190 s view at 22:49 with rain. Use the same atomic rename. Require marker consumption, a fresh `OK`, verified camera, time and weather in the observations. Compare only within one scene. Both requests release the forced time and weather on exit.

The Android importer targets `SGTA400` and accepts the known main IV CE structure up to 16 MiB. It leaves unsupported imports, including recognized episode titles, outside the profile. A successful transfer does not verify the game's checksum or a cold load. Export can copy other numbered slots without interpreting the campaign. The JVM test simulates Activity ownership and session state.

Other scripts in this directory include device automation and experimental research tools. They are outside the quick checks. Review inputs and the [device rules](../STATUS.md) before running them. Never point them at your only copy of a profile.
