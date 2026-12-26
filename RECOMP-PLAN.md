# LibreCity IV project plan

**26 December 2026 · Current milestone M0 · [Project log](fold8/STATUS.md) · [Source map](ARCHITECTURE.md) · [Tests](fold8/checks/README.md) · [По-русски](docs/ru.md)**

This is the single active plan. It supersedes earlier roadmaps, engine plans and proposed work orders in research notes. [Issues](https://github.com/LibreCityIV/LibreCityIV/issues) describe individual tasks. The log records results and device rules. Update the milestone and next decision here when evidence changes them.

**Purpose.** Let players enjoy Liberty City offline on Android, keep their progress and stay in control throughout a long session. Preserve IV's vehicle weight, pedestrian reactions, Euphoria, mission timing, muted light and sound. The current scope is the **original GTA IV campaign only**. Defer TLAD, TBoGT, optional features, mods and enhancements, including their tests and audits. Preserve data and save protections for every profile.

**Current target.** PC Complete Edition 1.2.0.59 on Android ARM64. Aim for 30 distinct displayed frames per second after warm-up on the Galaxy Z Fold8. Other devices need their own evidence. The target, test route, tools and architecture are working choices. Keep a reproducible control while testing alternatives.

[Priorities](#compass) · [Start here](#first) · [How to revise the plan](#learn) · [Parallel work](#team) · [Milestones](#milestones) · [Measurement](#measure) · [Acceptance](#sustained) · [Reliability](#reliability) · [Frame delivery](#delivery) · [Native code](#native) · [Streaming](#streaming) · [Rendering](#graphics) · [Sound and controls](#play) · [City and mods](#city) · [Release](#release)

<a id="compass"></a>
## What should survive a change of technology?

1. **Protect the player.** A lost save, unsafe device state or broken mission blocks promotion. Keep private inputs private and make recovery practical.
2. **Preserve the character of IV.** Judge the default in motion, with controls and sound. Keep changes to style, handling and quality independently optional.
3. **Make smooth play last.** At the same quality and responsiveness, spend less work and energy per displayed frame even at a steady 30 FPS. Preserve headroom for traffic, streaming and the worst moments of a long session. Listen for missed audio and check load times, heat and memory growth.
4. **Make claims testable.** State where the result applies, retain failures, check a different scene and give someone else a way to reproduce the decision.
5. **Keep the simplest path that works.** Count maintenance, startup and recovery costs. Removing a subsystem or leaving stock in place can be the best result.

Core can change the order, assignments, experiments and technical approach within the agreed scope. Bring a change of product purpose, supported audience or default gameplay trade-off to the owner. No review can relax [device safeguards](fold8/STATUS.md#device-rules), permissions or private-data rules.

<a id="first"></a>
## First work packages

**Current decision · M0 and baseline diagnosis.** Use **Clip Capture off** in the isolated IV test profile. Keep the original profile untouched. Record this setting in every comparison and separate [earlier recording-on runs](fold8/STATUS.md#lab-replay). Stop replay work. First investigate the [foreground freeze and transition timeout](fold8/STATUS.md#lab-off). Compare the last worker dependencies with normal waits. Use Perfetto scheduling, switch samples and SurfaceFlinger FrameTracer for this SurfaceView. Keep measuring residual display gaps and long-session heat. Change queue depth only if delays repeatedly build up there. A failed safety or matching check ends that trial.

Run measurement (A), reliability (B) and build reproduction (C) in parallel. [Core](#team) operates the device under the [device rules](fold8/STATUS.md#device-rules). A diagnostic run can inform M0 while host checks continue. Require a verified playable build, disposable profile, restorable installation and checked stop conditions first. An empty fixture never goes on the phone. Keep M1 qualification and performance claims separate.

| Order | First change | Evidence that closes the task |
| --- | --- | --- |
| A1 | Carry the tested [p99 #3](https://github.com/LibreCityIV/LibreCityIV/issues/3), [scheduler split #5](https://github.com/LibreCityIV/LibreCityIV/issues/5) and v2 clock audit into A3. Check recorded decisions against the host replay. | Keep the default CSV byte-identical. Test nearest-rank p99 in integer ns and count a boundary interval once. For a 50 ms gap, a request exactly on time and a buffer 1 ns late count once under `ready_only`. Replay the [host clock cases](fold8/STATUS.md#host-probes). |
| A2 | Account for foreground stalls and missing energy readings. Extend [drive series](fold8/checks/drive_series.py) to compare two native variants. | A one-second gap survives the report. An unsupported current stays unavailable. Synthetic valid and invalid native A/A, A/B and B/A cases pass the [comparison rules](#measure), including changed flags in the same APK. |
| A3 | Reuse the system [frame timeline](#measure) and existing app records first. Add only links needed to distinguish competing causes. | Identify duplicates, drops, changed clocks, replaced buffers, window restarts and unfinished frames, or mark gaps in coverage. Measure the cost of each extra probe. |
| B1 | Extend [invalid inputs #1](https://github.com/LibreCityIV/LibreCityIV/issues/1) and recovery checks through the last writable view and guest shutdown. Keep Android import limited to verified IV structures. | A marker never claims saved progress. Fault injection cannot replace the last known good copy with an incomplete file. Confirm real loads at M1. |
| B2 | Make guest allocation and mapping records reliable under exhaustion. | At 4,095 / 4,096 / 4,097 allocations and 511 / 512 / 513 views, every successful address is tracked and released. Refused growth leaves no allocation, descriptor or writeback behind. |
| B3 | Connect surface drain outcomes to the launcher. Keep the [handle race](https://github.com/doitsujin/dxvk/commit/1970773e61a605666504394a4c6205d1c801bf33) and teardown probes in the suite. Record the last completed stage on a stall. | Automate the [host interleaving](fold8/STATUS.md#host-probes) on the pin and test both patch orders. Verify the corrected result under concurrent publication. A failed launch, lost surface or stuck worker has an observable outcome and a recovery path. |
| C1 | Repeat [two clean fixtures](docs/build.md) on the integrated revision. Identify any remaining source of drift before preparing the private control. | A second setup reproduces the inputs. Record the manifest or the first failure and retry after correction. Never install the fixture. At M1, verify the [IV mission, persistence and lifecycle checks](#release) before using the playable APK as control A. |

**Next checks.** Look for [the reproduced query handoff](fold8/STATUS.md#query-overlap) on the device. Capture Main, Render and query workers on the next foreground stall. Verify [exit wakeups](fold8/STATUS.md#lab-join) after sustained play and test the [save warning](fold8/STATUS.md#iv-private-slots). Keep [mission play](fold8/STATUS.md#lab-campaign) separate from tuning and verify control after saving and cold loading.

The [absolute sleep](fold8/STATUS.md#lab-sleep) cut parked process CPU per displayed interval by 8–10% in both orders. Check moving and sustained play separately from PS12. The [stock wait alone](fold8/STATUS.md#lab-road-clock) showed a 12 ms difference in median Queue to display between launches. Test a [shared timing reference](fold8/STATUS.md#lab-display-phase) with the effective three-frame limit unchanged. Aim for about 25 ms from Queue to display in traffic, without more missed frames, late inputs or CPU work. Check several launch phases. Keep display reports and the fallback separate when their clock domains are uncertain.

[Drive 12](fold8/STATUS.md#drive12) points to a different memory path. Look for large GPU allocations on Render near long frames. Defer guest streaming pool changes until the arena is actually used. Test the existing `precise` compiler mode across sound and collision detection before specializing individual routines.

For [PS12](fold8/STATUS.md#lab-post), change scenes and check motion. The parked comparison saved busy cycles in both orders but active time rose at lower clocks. No same-frequency window qualified. Keep the goal of at least 5% fewer GPU cycles per displayed frame beyond A/A variation in both orders, with comparable clocks, no visual difference or reproducible worsening in gaps, stability or heat. Report active time as well. Keep clock policy fixed during shader comparisons.

**Decision after M1.** Which remaining problem matters most to a player on a warm route or a different scene? Select the smallest experiment that can change the answer. If the control already meets the agreed goals, verify it in sustained play before funding an optimization.

<a id="learn"></a>
## How to revise the plan

Before another local fix, ask **what creates this failure mode and what would change if that work were free?** Consider the critical path, rare stalls and energy separately. Look for work to remove, reuse, shrink, run less often or combine. Revisit the algorithm, platform and architecture as freely as the code. This applies to our own tools and renderer too. Distinguish protection against damage, a corrected defect and a cause shown to affect a real session.

**Look for a working solution first.** For a substantial change or a review of existing work, check if the mechanism is needed at all. Look at platform features, upstream code, related projects, forks, issues, PRs, experimental branches and research, including failed attempts. Reuse an implementation or adapt the idea when the license, compatibility, cost and game behavior fit. Keep local code only for a specific gap. Test any simplification against the same control and explain the choice in the existing change or log.

Spend most effort on confirmed problems. As a guide, allow roughly 60% for those, 25% for architectural experiments and 15% for overlooked opportunities. No quotas, time sheets or extra reports. Change direction when the evidence warrants it.

- **Routine fix.** A focused change, its test and one handoff suffice.
- **Experiment.** When a reversible trial beats debate, run it. Pick the cheapest comparison that could disprove the idea. Estimates can come from the trial. Keep the control and comparison criteria fixed. Core records each series once in the [log](fold8/STATUS.md). For an abandoned idea, keep the reason and what would reopen it.
- **Surprise or stalled work.** Pause the affected task. Compare the simplest explanation, keeping stock and one alternative outside the current approach. Run the cheapest check that separates them. If none can change the decision, stop and say what would reopen it.
- **High stakes.** For saves, safety, gameplay changes and promotion to defaults, have another person or agent independently check the decisive evidence. Keep the [promotion criteria](#promotion) and [device rules](fold8/STATUS.md#device-rules).

At a milestone or when stuck, ask a fresh reviewer how they would solve the player problem without seeing the proposed solution first. One useful counterexample is enough. Core changes this plan **only when the next action, priority or constraint changes**. Link the evidence and tell affected workers what to stop. A retry needs new information, a corrected method or a planned replication. Wait only for a named event with a deadline.

<a id="milestones"></a>
## Milestones and dependencies

| Milestone | Outcome | Exit decision |
| --- | --- | --- |
| **M0 · active** | Trustworthy host checks and a reproducible build | The A1–A3 and B1–B3 host checks pass, including failure and fallback cases. C1 reproduces the package inputs. Remaining device claims are explicit. |
| **M1** | Known playable baseline | One identified native build completes the opening IV mission, both cold loads, lifecycle checks and independent control runs (A/A). Record variation, missing coverage and a breakdown of delays. |
| **M2** | Decide which change improves play | A candidate beats A/A variation in both orders, passes [promotion](#promotion) and survives a sustained session. If the control already meets the goals, test it directly at M4. A failed trial earns no performance claim. |
| **M3** | Decide whether to replace a subsystem | If the measured cost justifies it, qualify a [native module](#native) against a simpler alternative. Require safe unload/reuse, differential tests and a whole-session gain. Otherwise retain the simpler path and record what would reopen the question. |
| **M4** | Sustained play in IV | Run the [sustained test](#sustained) on the chosen build, including an unchanged control if selected. Combine accepted changes one pair at a time, comparing with stock and each parent. |
| **M5** | Reproducible campaign and distribution decision | Record [coverage](#release), remaining defects, recovery procedure and what may be shared. Qualify each device independently. |

Host analysis and synthetic tests of the base game can proceed at any milestone. M1 precedes claims of device improvement. M3 prototypes can start from M1 traces without waiting for unrelated M2 work. M4 and M5 do not require every research idea to ship.

### What we know

* [Earlier phone runs](fold8/evidence/README.md) used different APKs. The opening mission and two loads on `765d91f1` do not certify the current tree. The `c041da70` drive had 69/2,013 intervals over 49.9 ms versus 25/2,047 on Winlator 150 with different cameras and traffic. Keep 150 as a historical reference. Its installer is retired.
* [The failed control](fold8/evidence/integrated-runs.json) stopped producing frames after the last recorded frame 4,413. Its cause is unknown. A truncated fast section cannot stand in for a completed run.
* [Early mission telemetry](fold8/evidence/iv-mission.csv) moved from 37.9 °C at the menu to 43.4 °C and status 2 in Hove Beach about seven minutes later. Scene and load varied. This motivates a long, repeated route without attributing the rise to a specific subsystem.
* In [an earlier drive series](fold8/evidence/ce-fusion-drive.csv), `basedrive2` had 133 long gaps in 5,091 intervals and `newdrive` had 10 in 5,114. The [builds](fold8/evidence/ce-fusion-builds.json) and conditions need isolating before crediting one optimization. Once the stock control is known, try to reproduce the lower gap rate with one change at a time.
* [Host findings](fold8/STATUS.md) motivate the first tests. [Earlier checkout checks](fold8/evidence/checkout.md) establish which stages ran. Neither establishes current phone performance.

<a id="measure"></a>
## How to measure and decide

**Measure lightly first.** Trace deeply to locate a cause, then repeat with minimal probes and near-player settings. Vary traffic, fast travel through streamed streets, rain or night reflections, physics, combat, a mission and extended free play. Save a scene outside tuning for an independent check where possible. When power is unavailable, compare CPU and GPU activity, wakeups, memory traffic, high clocks and heat separately.

**Connect each frame.** Use Perfetto, SurfaceFlinger and FoldProfiler to join session, window generation, input sample, simulation tick, render frame, submit, present ID and displayed buffer. Mark the final worker dependency, CPU running/runnable/blocked time, each sleep, GPU completion, requested target, latch and actual display where observable. Record clock domains, clock algorithm version, chosen branch, missing links and overwritten buffers. Preserve a short ring around stalls, including a final frame that never completes. Use FoldInputs only for individual diagnostic frames. Compare the cost of each probe against a run without it.

[Choreographer](https://developer.android.com/ndk/reference/group/choreographer) supplies expected times. Where supported, copy the existing DXVK timing reports at their consumer. Record which presentation stage was reported. Cross-check [Perfetto and SurfaceFlinger](https://perfetto.dev/docs/data-sources/frametimeline) coverage for the actual SurfaceView. A return from Present cannot date the visible image. Verify input latency with a physical control and high-speed video on a small sample.

**Explain each long interval.** Start with [raw intervals](fold8/checks/cadence.py) and the [four combinations](fold8/checks/road.py) of buffer ready and request on time or late. [Check acquire fences](fold8/checks/sf_frames.py) before attributing delays. The third latency field [can match Queue](fold8/STATUS.md#lab-fences). Label the previous display plus one game period as a proxy for the slot. Keep unmatched events unknown. The real compositor deadline may differ. Join [scheduler waits](fold8/checks/deadline_runqueue.py) between successive queue entries once, then identify the thread or dependency that held progress. A late submission and a busy GPU can coexist.

| Observation | Next controlled test | When to change course |
| --- | --- | --- |
| Ready buffer waits, or old images arrive on time | [Wakeup error, queue depth, display phase](#delivery) | If the queue is shallow, check composition, rotation, surface changes and latch timing |
| CPU misses submission, GPU waits | [Precise, PGO, register traffic, GJK](#native) | If no worker holds up the frame, check CPU energy and contention before another rewrite |
| GPU misses at lower sustained clocks | [PS12, secondary views, pixel scaling](#graphics) | If fewer pixels do little, check geometry, uploads, stores and synchronization |
| First visit stalls | [Resource request to first use](#streaming) | Select storage, decode, upload or pipeline creation by the measured wait |
| Regular display, rising power or audio faults | [Worker wakes](#delivery), [audio queues](#play), memory pressure | Keep the measured simulation rate, visibility, audio latency and input response constant |
| No new image, process exit or lost progress | [Diagnose and recover](#reliability) | Block promotion. Record the last completed stage and reproduce the failure on the smallest equivalent setup |

**Make native comparisons repeatable.** Call the unchanged control A and the variant B. Preserve the legacy native/Winlator report. Its strict [series validator](fold8/checks/drive_series.py) expects one build per platform and the 30 FPS DXVK limiter, FIFO, 60 Hz layer and 2040×1540 output or its rotation. Add an explicit native/native mode, including same-APK switches. Verify version, APK hash, actual enabled paths, profile, dependencies, driver, active limiter, output, settings and scene. Require exactly the declared difference and its necessary build artifacts. Give alternate pacing and display profiles named contracts. A diagnostic pair alone cannot certify a change.

1. Record Clip Capture, route, camera position, angles and FOV, speed, traffic, weather, time, mission phase, panel, brightness, charge state, cache state and initial thermal range. Set tolerances before reading performance. Reject mismatches and record why. Replaying input alone cannot guarantee an identical city.
2. Compare at least two independent sessions of the same control (A/A) to estimate variation. If unstable, isolate the source of variation before spending more runs. Alternate A–B–B–A and B–A–A–B across sessions. Report entire runs and matched segments separately. Use frequency-matched subsets for work estimates and natural frequency scaling for heat and energy.
3. Include a stationary view, first and repeated district entry, a turn away from the predicted route, crowds, a wet night, an interior and a bridge. For a sustained trial aim for 20–30 continuous minutes, or stop earlier at the [device limits](fold8/STATUS.md#device-rules). Repeat [190 s routes](fold8/checks/drive_path.py) within a session without cooling breaks. Keep a continuous session log alongside bounded window exports. Deduplicate overlaps and never invent intervals across unavailable samples.
4. Treat each independent session as one observation. Compute p50/p95/p99 from actual display intervals within a run. Keep paired session differences and report their range. Do not average window percentiles or count overlapping windows as independent trials. At 30 FPS report counts and denominators above 49.9 and 66.5 ms, gaps per 1,000, longest streak, time lost, stalls, replacements, frame age and input-to-display latency. Separate pauses from active foreground failures and CPU Present statistics from display statistics.
5. Log CPU time by role, GPU time per pass, clocks, simulation progress, audio failures, memory trend, thermal status and time to the stop threshold. Use [Perfetto power counters](https://perfetto.dev/docs/data-sources/battery-counters) where available. Separate rail measurements from whole-device battery data. Integrate valid power samples over actual timestamps. Show units, sign, source, sampling coverage and external power state. Report J/min and joules per newly displayed game frame. When unavailable, leave energy unknown. Report every start, stop and failed run, plus the common observation period for unequal sessions.

**Check for throttling.** Compare early and late laps with the same view and demand. Plot time spent waiting, active CPU and GPU work, frequencies, power and thermal status together. A lower frequency with lower demand and on-time delivery can be a success. Look for lost capacity under comparable work and recovery after natural cooling. Keep the cause unresolved if the signals disagree.

<a id="sustained"></a>
### Proposed M4 acceptance test

Use the M1 repeats to set the warm-up interval, route and tolerances before any comparison. A [21-minute drive](fold8/checks/README.md) can test streaming and heat. Keep a second scene outside route tuning. These are provisional targets for the stock-quality profile. Record any revisions before retesting both sides.

- Complete two independent sessions of at least 20 minutes each. Record every attempt, including early stops.
- On the warm section of each session aim for at least 29.7 new frames/s and at most 5 gaps over 49.9 ms per 1,000 display intervals.
- Require zero unexplained foreground stalls of 500 ms or longer, thermal stops, hangs or lost saves.
- Compare the first and last matched warm laps for worsening gaps, input delay, audio, memory growth and energy. Report individual misses even if the average passes.

<a id="promotion"></a>
### When a change becomes the default

Before running, declare one primary outcome, a useful effect size and regression limits for the other measurements. For example, investigate a 5% reduction in J/min or 30% fewer long gaps if the A/A spread is smaller. These are starting hypotheses. A result inside control variation, missing support for its primary metric or opposite effects by order is inconclusive.

A default performance change needs repeatable improvement in both orders, independent reproduction, a regression test and an exercised rollback. Compare stock appearance in motion, control response, audio, resource use, mission state and cold loads. For correctness fixes require a failing case that passes after the change. Reject a change that loses progress, changes authoritative events or hides missed frames. Publish separate scores for optional quality profiles. Lower crowd density, skipped simulation, fixed peak clocks and generated frames cannot establish an equivalent-quality gain.

<a id="reliability"></a>
## Reliability before speed

**Saves.** [The low-battery action](android/app/src/main/cpp/suspend_marker.h) writes a diagnostic outside the profile. Only report an actual confirmed slot write. [The IV reader](fold8/checks/iv_save.py) checks structure for one campaign. Preserve unknown formats and episodes. Exercise malformed, oversized, partial and nonempty corrupt fixtures.

In [publication and recovery](runtime/win32/kernel32_shim.c) protect the last known good generation, serialize writers and report failures of file and directory synchronization. Interrupt before and after each rename, during recovery, on full storage and with outstanding mappings. After restart the new or previous valid slot must be loadable. Test corruption and power-loss cases with synthetic data or copied slots only.

**Memory.** Reserve tracking capacity or undo the allocation on failure. Test concurrent reuse, stale IDs, aliasing, writeback and descriptor leaks. Track the [4 GiB guest window](runtime/core/mem.h), its 2.75 GiB general heap and 768 MiB streaming pool, largest free span, live bytes, peak duplicate copies, native RSS/PSS, swap and GPU allocations. Do not sum shared memory twice.

In [the allocator](runtime/core/mem.c), count repeated page returns, page faults and lock time. Test a bitmap of pages already returned before delayed reclamation. Clear the bits on reuse. For a 768 MiB pool with 4 KiB pages this needs 24 KiB. Protect headers and reused pages by generation, use the actual host page size and exercise 4/16 KiB hosts. Evict speculative work first under pressure. Evaluate [custom heap profiling](https://perfetto.dev/docs/instrumentation/heapprofd-api) only after calibrating overhead.

**Shutdown and restart.** Instrument [window borrowing](android/app/src/main/cpp/fold8_window.h), GPU waits, [guest stop](runtime/composition/guest_runtime.cpp) and resource release. Stop new work on the old generation, wake waiters and confirm rendering has stopped touching the surface before returning from destruction. A timeout alone cannot release a live resource. Test launch cancellation, lost focus, fold/unfold, rotation, repeated resume, failed acquire and worker timeout. Distinguish a blocked image acquire, present wait, GPU fence and worker join.

Recover the last phase on restart with a small local journal and [ApplicationExitInfo](https://developer.android.com/reference/android/app/ApplicationExitInfo) when available. If stuck drivers or workers prevent clean restarts, prototype [a separate game process](https://github.com/vaduur/LibertyRecompAndroid/blob/f4f6d8ae904d6d781671759d3d83c983768127d6/os/android/app/src/main/AndroidManifest.xml#L65-L78). Keep a single slot writer across processes and prevent restart loops.

**Rendering faults.** Verify cold compiles and concurrent publication on the pinned DXVK before any wholesale upgrade. Separately count ID wrap and actual end-command mismatches around 16,383–16,385 RAGE commands in reflection lists, following [FusionFix](https://github.com/ThirteenAG/GTAIV.EFLC.FusionFix/blob/b142d82fb045b32851191438950f9438a26b1c16/source/fixes.ixx#L61-L121). Check water buffer ownership and mixer shutdown only where traces point there. The failed control still needs a diagnosis.

<a id="delivery"></a>
## Frame delivery and thermal control

1. **One deadline owner.** Keep the [existing clock](tools/android/fold8_clock.h), cap, queue and hints fixed. Compare only the wait in the DXVK presenter against an absolute monotonic sleep. If wakeup tails worsen, test a short bounded polling interval calibrated from late wakeups. Reset the estimate after pause and rate changes. Measure presenter CPU, wakeups, jitter and deadlines. Do not feed limiter sleep back into the estimated work duration.
2. **Control queue age.** Record the effective D3D9 limit, swapchain size, frames in flight and wait sites. Separate [isolated bursts](fold8/STATUS.md#decision-review) from a sustained backlog. If a few windows dominate, trace what starts and ends each burst first. For recurring queue delay, test the current limit, 2 and 1 independently. Protect useful CPU/GPU overlap. Then schedule the next frame before reading input from measured critical-path time and the next usable display slot. Confirm actual panel rate and composition after each window change.
3. **Compare alternative pacing.** First use a [small Vulkan timing sample](https://docs.vulkan.org/samples/latest/samples/api/swapchain_present_timing/README.html) where supported. Compare [Swappy 2.1.3 and 2.3.0-beta01](https://developer.android.com/jetpack/androidx/releases/games#games-frame-pacing) with the working path. Supply the same Vulkan loader as Turnip, register the real queue, recreate bindings on surface change and turn off competing limiters and presentation timestamps. Verify the effective configuration per frame. Start at a fixed 33,333,333 ns with automatic interval and pipeline selection off. Check multiple images and waits, lost surfaces, dynamic refresh and telemetry coverage.
4. **Test Android performance hints separately.** Compare off, the existing IV-only manual session and supported [ADPF](https://developer.android.com/games/optimize/adpf) efficiency, surface or automatic duration modes. Discover capabilities, update actual critical thread IDs, separate measured CPU and GPU intervals and exclude deliberate waiting. Do not add overlapping core times together.
5. **Observe before adapting.** Every frame classify the late stage. Over longer windows compare thermal status, trend, [forecast headroom](https://developer.android.com/games/optimize/adpf/thermal), frequencies and energy. Handle missing forecasts with available status. Replay the proposed decisions without acting first. Under pressure pause speculative reads and warming, avoid needless menu redraws, then select cheaper proven paths. Only an opted-in mode may reduce world resolution or secondary-view quality. Change one step at a time, restore slowly with hysteresis and honor hard stops immediately. Track oscillations and time at each quality level.

On Fold8, try the [Game Booster+ per-game clock limits](https://galaxystore.samsung.com/detail/com.samsung.android.game.honeyplayplus?cntyCd=IDN) separately on **LibreCity IV · Lab**. Verify the initial values and restore them before release. Leave global settings, thermal protection, reference and owner apps unchanged. Change one limit at a time. Check actual frequencies on the busy cores and GPU against the same drive, then compare sustained heat, late frames and response. A slider value alone cannot establish that the cap took effect.

<a id="native"></a>
## Native ARM64 execution and ownership

**Working approach.** Let IV own gameplay and persistent state. Try moving costly calculations, batches of independent requests and private resource storage into native modules where the contracts are clear. Keep the translated game and DXVK available as controls. Evaluate renderer changes one pass at a time.

**Boundary.** Static recompilation already produces AArch64. The remaining costs include guest state, flags, stack traffic, precise floating-point behavior and how often the game crosses those boundaries. A native loop can remove much of that work internally. A 32-bit pointer remains 32-bit for every structure CE can still dereference. Preserve offsets, serialized layouts and save formats.

Follow the [zlib-ng bridge](runtime/native_overrides/zlib_ng_bridge.c) for private state. Map a compact guest identity to a native owner, generation and lifetime. Start with disposable indexes, decoded blocks and queues. Inventory readers, writers, pins, callbacks and in-flight GPU uses. Release the guest copy only after the last user has moved. Measure memory actually freed in CE and peak resident cost. A duplicate expanded cache consumes extra memory.

### How to qualify a replacement

1. Cover direct calls in the [lifter](tools/lift/gta4_lift.py) and indirect dispatch. Compare untouched code against a disabled wrapper first, since registering an override can affect flag analysis.
2. Keep the existing [translation checks](fold8/checks/ce_compare.py). Replay one function at a time on the host with synthetic inputs, edge cases and repeated object generations.
3. Compute both decisions on isolated inputs with only IV publishing. Compare live EFLAGS, registers, ordered writes, callbacks and visible results at the boundary, even when internal calls disappear.
4. Choose the path before any side effect. Restore full state for unknown calls, callbacks and exceptions. Use the original on uncertain lifetime, aliasing, invalid lengths or unsupported inputs.
5. Count accepted calls, fallbacks and mismatches. Stop at the first incorrect result. Measure with duplicate execution off and include dispatch and conversion overhead.

### Candidates for native execution

| Experiment | First implementation | Decision and failure cases |
| --- | --- | --- |
| Code generation | Compare ordinary and `precise` with and without [PGO](fold8/checks/pgo.py). Keep optimization and ThinLTO fixed, follow [legal flag combinations](fold8/checks/ce_toolchain.py) and train separate matching profiles. | Train on driving, collisions, weather, crowd, interior, loading and campaign-specific activity. Evaluate on held-out routes and missions. Track startup, code size, instruction cache and worker waits. |
| Direct calls | Use [XRC's register analysis](https://github.com/ps4star/XRC/blob/ef19e66f01acd371fd270dd4e93805bf750ec902/src/xrc_xmask.odin#L7-L15) to propagate XMM usage, then live and dirty integer registers across proven calls. Check the actual emitted loads and stores. | Compare on the unpack chain first. Test flags, stack aliases, SSE/x87 rounding and exceptional floats. Explore stack forwarding and invariant constants only when proved safe. |
| Layout and alternatives | Compare default LLD layout to profile-guided function order. Test context-sensitive PGO and CPU tuning separately. Evaluate BOLT only with trustworthy edge counts, symbols, relocations and unwind tests. | Function counts cannot substitute for measured branch counts. Compare individual hot paths with FEX or Remill where useful. A microbenchmark cannot justify changing the entire translator. |
| GJK support vertex | Recreate the [host experiment](fold8/STATUS.md#host-probes) here with synthetic tests. The previous [GJK microbenchmark](fold8/evidence/ce-fold-micro.csv) makes `precise` an important control. Record shape size, extension use, reuse per generation and consumer wait. Compare direct packed NEON with the same precise build and profile. | Keep normalization, first winning index on ties, exact coordinates, SIMD tails and observable writes. Test zero and unusual inputs, overflow in projections, overlapping outputs, deformation and address reuse. Count packing and lookup time. |
| Repeated collisions | Test expanded shapes only if reuse pays for rebuilding and extra memory. For larger static hulls test direction-based candidate sets with a proof of coverage. Observe cached simplex or starting directions for a pair of shapes. | Version both shapes and invalidate on teleport or broken contact. Fall back to the full scan on uncertainty. Compare normals, depth, contact order, impulses and trajectories. Check interaction with call optimizations separately. |
| Visibility | Test four spheres against shared planes before larger static clusters. Preserve plane order per sphere, return codes and optional distances. | Compare near-plane rounding, tails and callbacks against CE. The [NEON and scalar paths](runtime/native_overrides/rage_hotspots_neon.cpp) can add plane offsets in different orders. Reject false negatives before enabling culling. |

**Workers.** Trace the last job holding up simulation and the work distribution before adding workers. Compare fewer active workers, bounded work stealing and dependency-driven wakeups with the existing scheduler. Check contention and CPU time on the warm route.

**Shared world queries.** Use a bounded shared queue for independent rays, spheres and capsules against immutable snapshots. Include session, world and object generations, masks, excluded entity, original index and deadline. Cancel stale work on unload. Trial water contacts first, then optional audio occlusion and camera probes. Preserve hit order and overflow behavior. Keep wheel, weapon, damage and mission queries synchronous. A worker cannot call into unsafe game code.

<a id="streaming"></a>
## Streaming the next district

1. **Find the actual wait.** Join resource and archive IDs to requested range, read, decompression, CPU preparation, upload, first material use and consumer wait. [FoldStream](fold8/checks/stream_wait.c) addresses loader waiting. An OVERLAPPED file read in the current [Win32 layer](runtime/win32/kernel32_shim.c) can still call `pread` before returning. Measure which thread depends on it.
2. **Predict without reading.** Compare sequential read-ahead with a transition history learned on a different drive. Evaluate timely coverage, useful bytes per predicted byte, excess memory and wrong turns. Then issue bounded hints for immutable ranges only. Give current collisions, mission-critical assets, visible objects and audio priority. Cancel on turn, teleport, interior change, pressure or deadline risk. Stop if total work rises without shorter waits.
3. **Add semantics where justified.** A local index can relate placement, model, textures, LOD, material and first-use range to direction and speed. See [openRAGE's format tests](https://github.com/Two-Play/openRAGE/blob/6640074ab00da960e0b7613494130a9aca1b3640/docs/format-support-gta4.md) and [GTA4Unity's streaming choices](https://github.com/Infinity-Loops/GTA4Unity/blob/c107e46cf8ab4e3d42f9c0bf685f80bb732a3609/Assets/Scripts/IVUnity.ECS/Systems/StreamingDecisionSystem.cs). Key derived data by game, episode, input content, mod set and converter version. Cap space and fall back to original files on mismatch. Prepare geometry or alternative texture layouts only for proven repeat work and supported formats. Keep caches private.
4. **Change I/O semantics last.** If the consumer still blocks, study [the Y700 queue](https://github.com/haha2345/gta4-recomp/blob/e04c7b0d9f36527ff01d96286194d58d5df70498/runtime/win32/kernel32_shim.c#L4818-L4942). Change ReadFile, GetOverlappedResult, completion, handle ownership and shutdown together. Test missing events, canceled work, EOF, short reads, errors, close/reuse, a full queue, out-of-order results and shutdown before signaling. Never report success while pending. Retain the synchronous fallback before admitting a request.

<a id="graphics"></a>
## Rendering without losing the look of IV

**Rare visual audit.** Only after a major milestone, Core occasionally looks at a few matched frames or short clips from the main IV campaign alongside a trusted reference. Use comparable scene, camera, weather, lighting and settings. A previous LibreCity build alone can hide a longstanding defect. Judge the overall look and movement, then texture detail, shadows, lighting, reflections and draw distance. If no comparable reference exists, note that limit in the existing log. No schedule, per-change checklist or separate report.

At the next such audit, look at the asphalt near the parked car from the same distance and angle in both versions. The player noticed unusually low texture detail. The cause and whether this is a regression remain open.

**If postprocessing is expensive.** Test the [PS12 specialization](fold8/checks/gpu_shader_post.py) behind one switch in the same APK. The [earlier three frames](fold8/evidence/gpu-post-check.csv) matched. The [drive comparison](fold8/evidence/gpu-triples.csv) has only four windows matched for speed and GPU frequency, about 6.8 seconds per variant. Those rows do not identify the active shader.

Verify the exact program, inputs and `c79.w = +1` before selecting it. Count activations and return to the original shader on any mismatch. Separate image readback from timed runs. Compare output channels, final and subsequent frames, camera cuts, headlights, rain, interiors, exposure, focus, changed materials and switching back. Track variant count, misses, GPU time and energy. Only then extend dependency analysis to expensive output channels using dxbc-spirv and SPIRV-Tools.

| Area | Work to authorize after attribution | Proof or reason to stop |
| --- | --- | --- |
| FoldDepth and queries | Cover [partial or wrong-device clears #2](https://github.com/LibreCityIV/LibreCityIV/issues/2). Compare the [bridge](runtime/d3d9_bridge/dxvk_backend.cpp) against [DXVK EVENT and OCCLUSION completion](https://github.com/doitsujin/dxvk/blob/19ed75f1c86109b3a4b9dddf1937d12fc32230e3/src/d3d9/d3d9_query.cpp#L129-L226). Measure repeated polls, forced submission and stale answers. | All four cascades stay ambiguous in both invalid cases. Compare depth, stencil, color and future visibility. Synthetic ready results cannot certify GPU completion. |
| Secondary views | [Road snapshots](fold8/evidence/scene-passes.csv) give groups 19 and 21 a combined 545 draws. Test water and environment reflections as hypotheses against [FusionFix](https://github.com/ThirteenAG/GTAIV.EFLC.FusionFix/blob/b142d82fb045b32851191438950f9438a26b1c16/source/reflectionmsaa.ixx#L403-L455). | Join frame, phase, view matrix, program, texture generation, mip and first reader. Compare CPU preparation and GPU cost separately at the shore, looking away, at a mirror and in wet traffic. Never skip from matching dimensions or counts. |
| Shadows and geometry | Reuse unchanged static candidate lists first. Keep dynamic casters. Test [shadow indices](https://github.com/zeux/meshoptimizer) and conservative depth culling in observation mode. Test the [direct atlas](https://github.com/ThirteenAG/GTAIV.EFLC.FusionFix/blob/b142d82fb045b32851191438950f9438a26b1c16/source/shadows.ixx#L333-L369) separately. | Invalidate on view, light, animation, weather and load changes. Include offscreen casters, moving vehicles, wires and cutout foliage. Reducing tile resolution, changing comparisons or reusing stale views is a quality option. |
| FoldBatch | Keep opt-in. Calculate [CPU cost per saved draw #4](https://github.com/LibreCityIV/LibreCityIV/issues/4) from the same retained sampled frames. Distinguish state checks, upload, copy, submission and waits. | Return unavailable at zero savings. [Earlier batching](fold8/evidence/README.md) removed 25.37% of draws but added 0.705 ms of render-thread CPU. Require whole-frame benefit. Try avoiding generation of commands upstream. |
| Memory traffic | Extend the [render graph](fold8/checks/render_graph.py) across frames with versions, aliases, partial writes, clears, resolution, copies, MSAA, history, CPU reads and queries. Identify one dead store or same-pixel pass pair. | Unknown consumers retain their original work. Verify bandwidth and total GPU time. [Local read trials](fold8/evidence/gpu-local.csv) give no blanket reason to merge passes. Neighborhood filters need different treatment. |
| Compilation | Add [pipeline creation timing](fold8/checks/vk_draw_patch.py), first use and blocked consumers. Compare cold and warm runs. | Separate D3D9 shader hits from Vulkan pipeline readiness. Record native completion and the first blocked frame. Only repeated blocking misses justify targeted preparation. |
| FoldPipeline | Open only after measuring stalls on first use. Use the FusionFix development [material profiles](https://github.com/ThirteenAG/GTAIV.EFLC.FusionFix/blob/b142d82fb045b32851191438950f9438a26b1c16/source/shaderwarmupprofiles.hpp) as a reference. Build local profiles per episode and mod set. Warm proven misses in bounded batches using native completion, since guest EVENT can signal early. | Check time to first control, misses on both city visits, memory and cache compatibility. Limit extra startup cost and thermal load. |
| Native Vulkan | For measured submission or bandwidth costs, prototype one opaque pass with persistent buffers and indirect draws before expanding D3D9 commands. | DXVK keeps device, queue, synchronization and presentation ownership in the trial. Account for synchronization, memory, barriers and fallback. Require multiple independent pass wins before considering a renderer replacement. |

**Once the reflection is identified.** For a planar reflection, bound the view by the visible reflecting surface with a margin for distortion and filtering. For an environment map, first reuse a static candidate list. Test skipping an update only when the camera, transforms, lighting, animation, time and every input generation agree. Compare the output and later frames after a sharp turn, a streaming event and a reused texture slot. Preserve full updates on uncertainty.

**Optional quality profile.** Classify the world/HUD boundary without changing output, using [Y700's approach](https://github.com/haha2345/gta4-recomp/blob/e04c7b0d9f36527ff01d96286194d58d5df70498/runtime/d3d9_bridge/vulkan_adreno_ops.cpp#L5303-L5332) as a hypothesis. Cover menus, minimap, phone, scopes, cutscenes, subtitles, postprocessing and a later return to 3D. Choose scale before the first 3D draw from a complete command list or a verified scene type. A late HUD signal cannot recover detail already lost. An unknown scene stays at native resolution. Keep UI, aim coordinates and output surface fixed.

Use a 100% control with no extra pass. Then compare 100%, 90% and 80% in both world axes (100%, 81%, 64% pixels) through the same scaling path. Account for all resident target sets and retire them only after GPU completion. Measure the slope with a cheap filter, then [SGSR1](https://github.com/SnapdragonGameStudios/adreno-gpu-vulkan-code-sample-framework/blob/60a13ff4bfa2eb4e5b293babbeccb9be9e4bfc4f/samples/sgsr/shaders/sgsr_shader_mobile.frag) and FSR1, including all transitions. If savings survive filtering, test a [Filament-style controller](https://github.com/google/filament/blob/v1.82.0/filament/src/details/View.cpp#L325-L423) only on GPU-bound windows. Ignore pauses, compilation and deliberate sleep.

**Research reserve.** SGSR2 and Arm ASR require verified motion, depth, jitter, history and reset behavior. Test disocclusion, foliage, rain and headlight trails. Frame generation, neural rendering and ray tracing require compatible hardware, stable base performance, a separate input-latency result and spare thermal budget. Exclude [Adreno Neural Fusion](https://github.com/SnapdragonGameStudios/adreno-neural-fusion/blob/2f29921da1453acd2fa428cfa05db15e9ef39a85/README.md#L60-L65) from the Fold8 baseline. Count generated images separately.

<a id="play"></a>
## Sound, media, camera and controls

* **Audio delivery.** Verify the opened [OpenAL/DirectSound path](runtime/audio/dsound_openal_shim.c), backend, sample rate, burst, capacity, active buffer, sharing, latency and EAX. Distinguish guest DMA starvation, stopped sources and output underruns. Do not rely on the generated Oboe section alone.
* **Wakeups.** Compare the 1.5 ms DMA polling schedule to waking near the next required transfer. Preserve guest notifications. Try [LatencyTuner](https://github.com/google/oboe/blob/1.9.3/src/common/LatencyTuner.cpp) at the stream owner if needed. Consider [AAudio loopback](https://github.com/haha2345/gta4-recomp/blob/e04c7b0d9f36527ff01d96286194d58d5df70498/runtime/audio/dsound_openal_shim.c#L532-L635) only with a real-time-safe callback. Test a producer stall, device change, focus loss, radio, dialogue, pause and restart. Include latency and wakeups in the result.
* **Spatial sound and media.** Establish where separate voices still exist before adding optional room or sparse ray occlusion. Preserve speech and radio through a doorway and avoid double reverb. For ADPCM verify predictor history, block boundaries and bit-identical PCM before parallelizing independent voices. Profile [Bink](runtime/video/binkw32_ffmpeg_shim.c) on actual playback, verify seek/keyframe behavior and compare row CRC via zlib with padded inputs. Measure cutscene stalls and sync independently of driving.
* **Input and camera.** Timestamp touch, controller and gyro through guest consumption and first visible response. Verify remapping, vibration, coordinates, aspect and safe areas on each display, rotation and resume. Test unbuffered delivery and sampling the latest stick position separately. Preserve all button transitions and relative events. Check aiming, steering, menus, a tight courtyard and camera collision. Keep scripted views and manual aim authoritative. A later camera update must agree with culling, shadows and reflections.

<a id="city"></a>
## Animation, street life and optional changes

Optional features in this section and elsewhere are deferred. Work here only if a measured problem in stock IV leads to it.

Use the design of later RAGE systems as a reference for independently written modules. Apply the ideas of SceneStreamer, WorldProbe, GJK pair caches, FrameAccelerator and PedAILodManager to IV's own contracts. No dependency on another game's source tree, code, shaders, data or tools. Keep IV's vehicle simulation, Euphoria, script VM, navigation goals, combat outcomes and save format.

1. **Existing clips first.** Measure track lengths and time coherence in [keyframe evaluation](runtime/native_overrides/rage_hotspots_neon.cpp). Compare the linear scan to a per-player cursor and binary search on seeks in verified sorted long tracks. Reset on wrap, rewind, replacement and unload. Preserve equality at keys. Cache track-to-bone and filter mappings by skeleton generation. Study [ozz sampling](https://github.com/guillaumeblanc/ozz-animation/blob/master/src/animation/runtime/sampling_job.cc) and consider ACL only for measured storage pressure with joint error limits.
2. **Crowd budget.** Observe cost, importance and update frequency separately for AI, pose and secondary motion. Stagger distant cosmetic updates with hysteresis, following the [animation budget model](https://dev.epicgames.com/documentation/en-us/unreal-engine/animation-budget-allocator-in-unreal-engine). Preserve clip time, root motion, critical bones, speech and events. Restore full updates for danger, aiming, interaction, missions and camera changes. Test an abrupt turn, hard braking and dialogue in the same crowd. Leave behavioral changes optional.
3. **Movement and navigation.** Compare [stock get-up](runtime/motion/iv_getup.c) choices in observation mode near slopes, doors and taxis. Score a small set of IV poses before trying visual IK or motion matching. Measure clipping, foot sliding, capsule location and time to control. For a reproducible blockage try local, expiring obstacle updates inspired by [Detour](https://recastnav.com/classdtTileCache.html). Preserve mission destinations. A new background action such as taking shelter must release its reserved spot on danger, unload or mission start.
4. **Light and weather.** Test distant static lights with bounded visibility history, fade to the near representation once and check bridge, occluder, tunnel and return at fixed exposure. Keep new lighting, SSR, contact shadows, wheel splashes, rain, handling and restyling separate. Require one documented scene defect before promoting any corrective fix.
5. **Mods.** Start with a read-only, versioned snapshot and phase-limited proposals. One owner validates and publishes each event once. Test each FusionFix change in isolation against clean IV, then in combinations. A local selector must identify versions, dependencies, conflicts, cost, permissions and removal. Preserve [existing switches and episode limits](fold8/mods/README.md).

<a id="wet-street"></a>
### Acceptance scene under the tracks in Hove Beach

This is a proposed device test. Walk from dry pavement through a shallow puddle and back after rain. Lock camera, exposure, hour and route. Repeat stock twice and resolve any mismatch before testing. Each effect must turn off without rewriting a slot. Compare one change at a time in motion, then a different neighborhood, a mission and a reload.

| Check | Expected outcome |
| --- | --- |
| [Footstep and slope #6](https://github.com/LibreCityIV/LibreCityIV/issues/6) | One contact per session, actor, step and foot. The sound, splash and ripple agree. No duplicate event, dry ripple or crossing of the curb. Check stairs and a moving taxi. |
| [Rain emitter #7](https://github.com/LibreCityIV/LibreCityIV/issues/7) | Changing rain speed preserves unrelated FusionFix settings. Check gusts separately while turning the camera. |
| Wet footprints and lights | Optional tracks fade after exit. Contrast, shadowed faces, reflected lights and transitions survive turning away and back. |
| Mechanics | Same stride, vehicle response, fall recovery, pedestrian reactions, speech and mission triggers. Record input delay, display gaps and cost with each switch off and on. |

<a id="release"></a>
## Campaign, device and release checklist

Use only a private, isolated offline build with copied slots and natural cooling. Follow the [device rules](fold8/STATUS.md#device-rules) before any phone work. Preserve build 150 and owner settings. Stop on owner activity, loss of focus, thermal status ≥3 or SKIN ≥45 °C. Log and verify restoration. A stopped trial remains in the record.

| Check for the original IV campaign | Evidence needed |
| --- | --- |
| Start and progression | Build hash, campaign and scene. For IV repeat [The Cousins Bellic](fold8/evidence/iv-mission.csv). Confirm a voiced mission, driving, combat, interior transitions and later checkpoints in IV. Record progression gaps and full playthrough status separately. |
| Persistence | Create an autosave and load it in a fresh process. Create a manual slot, restart and load with only that copied slot present. Verify the actual mission state and player control after each load. Process IDs, a slot header and a rendered menu alone cannot establish progress. |
| Lifecycle and comfort | Touch and controller across walking, aiming, driving and menus. Check audio, suspend, restoration, both screens, orderly quit, relaunch and a sustained drive. Exercise the fallback for every enabled feature. |
| Portability | Independent clean checkout, [input validation and packaging](docs/build.md), clear rejection of unsupported inputs, private build manifest and a documented path back. Test another device before claiming it. |

**Dependencies.** Keep [pinned sources](fold8/checks/android_sources.txt), [native manifests](fold8/checks/native_inputs.py) and [APK checks](fold8/checks/apk.py) reproducible. Compare one toolchain, library, upstream patch or driver at a time. Include stable and preview candidates with a reason to test each. Check usage on the actual path before upgrading. Treat external code as design references until reuse terms and compatibility have been checked.

**Driver comparison.** Keep Turnip hash enforcement in the normal APK. Build a separate diagnostic profile for the system Vulkan driver and alternative Turnip A8xx versions. Separate [loader selection](android/app/src/main/cpp/adreno_driver.cpp) from the [DXVK window and clock patches](tools/android/apply_dxvk_android_patch.py). Run each driver in a fresh process with its own compatible caches. Record the actual loader, version and library identity. Extend the [memory probe](fold8/checks/map-caps.c) with depth and BC texture formats, queries, rotation, actual presentation, image checks and teardown. Keep the known path on failure.

### Recording a result

Start with `python3 -B tools/check.py`. Run [targeted checks](fold8/checks/README.md) and `python3 -B fold8/checks/verify.py` on a prepared Mac, adding `--host` for native probes. State what skipped. After each series update the log with revision, variant, environment, conditions, outcome, rejected attempts, remaining risk, rollback and the next question. Keep only sanitized evidence.

Resolve [permissions](notices/README.md) per component before redistribution. Keep private game inputs, generated code, archives, saves, keys, user data and build products out of Git. A public package and a release date remain separate decisions.

<a id="team"></a>
## Working in parallel

Specialties define who edits shared files. Anyone can challenge Core, change the proposed task or recommend retiring their own work. Core checks boundaries for duplicate caches, conversions and copies, guest crossings and competing schedulers. Test combined changes for latency, heat and memory against each parent. Use one writer per short-lived branch, this plan for priorities, Git for code and the [log](fold8/STATUS.md) for decisions.

### Who starts where

| Role | First independent result in M0 | Next result and shared files |
| --- | --- | --- |
| **core** | Run protected, repeatable controls. Check profile restoration and compare foreground stalls, latency, energy and heat. | Integrate tested commits. Own JNI, MainActivity, shared CMake files, builds, device access, plan and log. |
| **performance** | Localize repeated stalls and lost capacity in actual runs. Test the smallest change that separates competing explanations. | Own the clock, offline reports, comparator and matching rules. Quantify missing observations and probe cost. |
| **runtime** | Prevent losing saved progress on failed writes. Test whether a simpler lifetime model removes the failure mode. | Own Win32, guest allocation, streaming, native modules and the lifter. Compare bypassing an expensive compatibility path with stock behavior. |
| **graphics** | Connect the smallest useful trace from D3D9 through submission and presentation. Test removing redundant work in the measured path. | Own DXVK patches, the D3D9 bridge and graphics probes. Compare alternatives with identical visible results and real GPU completion. |

With **three agents**, core also covers performance. Start with the short A1 cases while C1 builds. If integration becomes the bottleneck, get a fourth reader to reproduce a result before opening more work. Change team size at the next round. A reviewer can work read-only at any time.

### Proposed first three rounds

| Round | Core | Performance | Runtime | Graphics | Decision |
| --- | --- | --- | --- | --- | --- |
| **M0a** | Clean fixture and build manifest | A1 p99, boundary tests | B1 invalid slot tests | B3 isolated interleaving test | Reproduce each result separately. Record the first setup failure if blocked. |
| **M0b** | Honest low-battery result and power inputs | A1 deadline cases, A2 native comparison | B1 interrupted writes, then B2 allocation limits | B3 pinned correction and wait diagnostics | Check the corrected failures, publish the synthetic timeline example and freeze its version. |
| **M0c** | Connect the sources and retest C1 | A2 stall reporting and A3 joins | B2 mapping limits, reuse and shutdown | A3 render events and B3 teardown | Check one integrated SHA, including an incomplete frame and a window restart. Record open defects before M1. |

These are groups of independent changes. Merge the smallest tested piece as soon as its dependencies are accepted. If one piece stalls, continue unrelated work and keep that milestone open. Only merge dependencies through core. If a worker needs an accepted prerequisite, merge the agreed core SHA into the worker branch and repeat the tests before resubmitting.

**First shared test.** Performance supplies a versioned synthetic example before the three producers depend on each other. Keep the existing [FoldProfiler CSV](fold8/checks/present.py) readable. Use a separate stream for additional events. Core provides session, surface generation, input, tick and foreground state. Graphics links render, submit, present, clock domain, branch and effective limiter. Performance joins display feedback only with a verified link. Include a 50 ms gap with an on-time request and a buffer 1 ns late, a dropped event and a surface restart that reuses frame IDs. Expect one `ready_only` and no join across the restart. Everyone else can use synthetic inputs while waiting.

<a id="team-start"></a>
### Start or resume a round

The optional `tools/team.py` helper needs only Git and Python. Use one **clean, committed revision** containing this plan and the helper. Review the intended files by name. A detached HEAD works. A new worktree cannot see uncommitted changes. Pick an unused directory outside every checkout, under an existing parent.

```sh
python3 -B tools/check.py
python3 -B tools/team.py start "$HOME/lc-m0a" --agents 4
python3 -B tools/team.py start "$HOME/lc-m0a" --agents 4 --apply
python3 -B tools/team.py status "$HOME/lc-m0a"
```

The first `start` previews the layout. Only `--apply` creates local branches `team/lc-m0a/<role>`, worktrees and local metadata. With `--agents 3` the performance tree is omitted. This does not open chats, install anything, push or merge. Open one chat per role in the corresponding directory. A single coordinator can also assign those directories to workers explicitly. Confirm the working directory and branch before edits. Never edit another worker's checkout.

Use `python3 -B tools/team.py status` for branch state. Leave a local `note` only for a blocker, pause or handoff. It replaces the prior note and records the commit automatically. Keep private data out.

To resume, read the plan, log, board and `git status -sb`. Inspect the diff, confirm the prior writer has stopped, then repeat the last check. If a startup was interrupted, `status` identifies missing trees. Check `git worktree list` and local branches. Reattach a surviving branch only after verifying its owner and revision. Create a missing branch only from the recorded base. Leave ambiguous work intact.

### Review one result at a time

1. **Worker.** Keep changes focused. Check new files explicitly since `tools/check.py` uses the Git index. Run the [required checks](#release). On a clean branch use `python3 -B tools/team.py note --submit "Result, checks or link, any skips or risks, rollback"`. Freeze this commit for review. A new commit needs a new handoff. For findings without code, a plain note suffices.
2. **Core.** Inspect the diff and resolve any `CHECK` warnings first. `REVIEW` identifies a submitted commit. It does not certify tests. Merge one reviewed SHA at a time from a clean tree with `git merge --no-ff --no-commit <sha>`. Check the combined diff and tests before committing. Abort a failed pending merge. For a later regression, disable the switch or revert the merge with the verified core parent.
3. **Next step.** [Reconsider the next task](#learn). If needed, start from the accepted core SHA. Reproduce C1 independently in a fresh checkout before M1. Keep each worktree until its owner confirms all edits and evidence are accounted for.

`status` returns 0 for no flagged paths, 1 for paths to review and 2 for an incomplete check. `ANCESTOR` means a commit is in core history, even after a revert. Squashing and cherry-picking break that tracking.

### Resource limits and the next milestones

- Run lightweight tests in parallel. Give each job its own private `WORK`, temporary files, dependency build, output, profile and explicitly selected lift inputs outside Git. Share only immutable, verified inputs such as the source archive cache. Schedule one heavy build or timing run at a time on a resource-constrained Mac.
- Core builds a comparison series sequentially with the same private signing identity. The [packager](fold8/checks/apk.py) generates a key in a fresh output directory. Archive each result privately before the next build. Record the SHA, APK hash, actual feature states and driver. No worker installs a fixture or reserves a phone.
- M1 has one appointed device operator following the [device rules](fold8/STATUS.md#device-rules). A role or note grants no device reservation. Freeze both manifests, scenario, analysis version and acceptance limits for the whole series. A shared runtime change needs a fresh control. An analysis change needs reprocessing both sides from complete raw data or a repeat.
- During M1–M3, other roles can build isolated experiments while the operator compares one factor. At M4 test stock, each parent and the pair. If the combination fails, keep the known good parent and isolate the interaction. At M5 reproduce the chosen revision without relying on a worker's cache, chat or private build directory.
