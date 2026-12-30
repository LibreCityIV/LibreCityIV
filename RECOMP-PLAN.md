# LibreCity IV project plan

**30 December 2026 · M2 comparisons and M4 trials · [Project log](fold8/STATUS.md) · [Source map](ARCHITECTURE.md) · [Tests](fold8/checks/README.md) · [По-русски](docs/ru.md)**

This is the single active plan. It supersedes earlier roadmaps, engine plans and proposed work orders in research notes. [Issues](https://github.com/LibreCityIV/LibreCityIV/issues) describe individual tasks. The log records results and device rules. Update the milestone and next decision here when evidence changes them.

**Purpose.** Let players enjoy Liberty City offline on Android, keep their progress and stay in control throughout a long session. Preserve IV's vehicle weight, pedestrian reactions, Euphoria, mission timing, muted light and sound. The current scope is the **original GTA IV campaign with a gamepad**. Defer touch controls. Defer TLAD, TBoGT, optional features, mods and enhancements, including their tests and audits. Preserve data and save protections for every profile.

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
## Choose what improves sustained play

**Make the integrated build last.** An [earlier drive](fold8/STATUS.md#lab-21) completed 21 minutes with 0.2 °C to spare. The [current combination](fold8/STATUS.md#lab-mix-heat) reached the thermal stop after 17 minutes, long after its worst display gaps. The next decision is how to reduce steady work at 30 FPS on [High](fold8/STATUS.md#lab-visual) while keeping headroom for traffic and streaming. Measure [repeat visits](fold8/STATUS.md#lab-mix-scene) at launch and motion temperatures comparable with the control. Investigate rare stalls separately. Check an integrated candidate on the long route, [resume](#play), [impact](fold8/STATUS.md#lab-mix-impact) and an independent [campaign episode](#release). Keep parent builds for attribution and rollback.

* **CPU and heat.** Keep [ordered arithmetic](fold8/STATUS.md#lab-xm-use) with [profile guidance](fold8/STATUS.md#lab-profile-use) as control. Try the [separately trained lift](fold8/STATUS.md#lab-separate-use) on the first and later descents to goal 6 outside training. Compare Main, Render and workers under equal [clock ceilings](fold8/STATUS.md#lab-freq). Judge heat and delays over the full session at natural clocks.
* **Stalls.** The [targeted navigation wake](fold8/STATUS.md#lab-nav-signal) shortened a real wait. [A24](fold8/STATUS.md#lab-separate-use) and [B27](fold8/STATUS.md#lab-high-clear) again tied delays to worker 2017. Identify the lock with switch stacks before enabling that wake. For high Render CPU, sample the code before Present. Keep Turnip after the [system driver stalls](fold8/STATUS.md#lab-vkroad) and [Legacy descriptors](fold8/STATUS.md#lab-desc) for now. Splitting secondary command buffers increased [direct reclaim](fold8/STATUS.md#lab-split) in both orders. [Reused pools still grow](fold8/STATUS.md#lab-returned-pool). [Smaller allocations](fold8/STATUS.md#lab-pool-chunks) still stalled display.
* **GPU and heat.** [36% fewer pixels](fold8/STATUS.md#lab-pixel-cost) saved about 13% of GPU cycles at natural clocks. Keep native resolution and the [original daylight shader](fold8/STATUS.md#lab-lit-cost). Two repeated descents added [787](fold8/STATUS.md#lab-high-cascades) and [791](fold8/STATUS.md#lab-shadow-objects) shadow draws. Try [the typed clear](fold8/STATUS.md#lab-high-clear) with the trained lift. GPU cycle estimates fell 5–6% at comparable draw load, while both trials saw more direct reclaim. [Depth and atlas matched](fold8/STATUS.md#lab-clear-proof) after geometry in two parked frames. Compare clear and draw in the same process, then confirm sustained delivery and appearance in motion before changing defaults. Keep the original caster lists until actual mesh bounds prove geometry cannot affect any atlas consumer.
* **Sound.** The [mixer clock](fold8/STATUS.md#lab-mixer) cut write-to-completion time from 163–175 to 80 ms. Test starvation, restart, pause and sustained playback with [drained buffers](fold8/STATUS.md#lab-play-end). Keep event wakeups separate.
* **Workload.** After [two early exits](fold8/STATUS.md#lab-blocked) and [one long standstill](fold8/STATUS.md#lab-cycling), keep the 23 m criterion and try a real return through an earlier district. Retain the full route. Test traffic, distances and the reference profile separately. [A single explosion repeated](fold8/STATUS.md#lab-action). [A shot ended early](fold8/STATUS.md#lab-shot-end). A [single collision](fold8/STATUS.md#lab-mix-impact) repeated. Verify the shot reaches its target before mixing events. [Roman2](fold8/STATUS.md#lab-lookout) confirmed the replay skip, incoming call and both arrivals on foot. Identify the selected contact in the game before dialing. Test the warning and return in the original cab in one attempt. After completion, verify the changed mission count in play, in the new slot and after a [one-slot cold load](fold8/STATUS.md#lab-replay-save).

**Current control.** Use the [isolated USB build](fold8/STATUS.md#lab-guard) with an independent stop on lost contact. Keep High, **Clip Capture off**, Turnip, PS12, reserve, absolute sleep and the default worker wake. [Two drives of the same build](fold8/STATUS.md#lab-usb-aa) had similar CPU cost and different stalls. Match the route and clocks, then confirm with light collection. The [interrupted drive](fold8/STATUS.md#lab-transfer) failed the motion comparison. Recheck the first descent outside training and retain every later lap. Keep the [save control](fold8/STATUS.md#lab-save-retry), original profile and reference 150 intact. Exclude [recording-on runs](fold8/STATUS.md#lab-replay).

| Work in parallel | What closes it on this build |
| --- | --- |
| [Campaign and persistence](#release) | Keep the fresh autosave and manual load chain reproducible. Use the taxi, passenger exit and conversation as an independent workload. Combine later checkpoints into one attempt when possible. |
| [Lifecycle and recovery](#reliability) | Check dialogue and sound, control paths, an intentional suspend and return, normal exit and restart. Investigate any loss of control, failed write or failed handoff. Keep coverage gaps explicit. |
| [Same-build comparisons](#measure) | Use [the M1 spread and tolerances](fold8/STATUS.md#lab-control). Compare both orders, 170 s of each 190 s drive and matched 100–600 m segments. Record excluded distances and unmatched windows. Confirm with light collection and a scene outside route tuning. |

[Core](#team) operates the device under the [device rules](fold8/STATUS.md#device-rules). Require a verified playable build, disposable profile, restorable installation and checked stop conditions. Never install an empty fixture. A failed safety or matching check ends that trial. Use Perfetto scheduling, switch samples and SurfaceFlinger FrameTracer for this SurfaceView. Change queue depth only if delays repeatedly build up there.

**Retain the M0 checks.** A1–A3 cover [p99, scheduling](fold8/STATUS.md#host-probes), [stalls and unavailable power](fold8/STATUS.md#slot-retest), [native comparisons](fold8/checks/drive_series.py) and [frame identity](fold8/STATUS.md#lab-fences). B1–B3 cover [save recovery](fold8/STATUS.md#iv-private-slots), [allocation and mapping exhaustion](fold8/STATUS.md#first-integration), surface drain and [teardown races](fold8/STATUS.md#parked). C1 repeats [two clean fixtures](docs/build.md) on the integrated revision. Repeat affected checks when the control changes.

**Next checks.** Keep [targeted exit wakeups](fold8/STATUS.md#lab-exit-default) enabled for IV. The rollback reproduced the timeout. Check exit again after sustained play. Investigate the separate [query handoff](fold8/STATUS.md#query-overlap) on the device. Capture Main, Render and query workers on the next foreground stall. When Main waits for [navigation](fold8/STATUS.md#lab-navigation), capture both stacks at the blocking switches. [Worker 2017 slept twice](fold8/STATUS.md#lab-primary) during a longer wait. Identify whether Main is loading or unloading before waking a search early. Preserve the protected data and AI decisions.

Keep the [two-slot retry and visible warning](fold8/STATUS.md#lab-save-retry). The [joint steering and throttle path](fold8/STATUS.md#lab-later) worked in a mission. Preserve separate checks for clean guest exit, controller return and slot restoration. Repeat a cold load and suspend without instrumentation. Check a physical gamepad when available.

The [absolute sleep](fold8/STATUS.md#lab-sleep) cut parked process CPU per displayed interval by 8–10% in both orders. On the [road](fold8/STATUS.md#lab-road-sleep) it saved 2.6–8.5% with more long intervals in both orders and incomplete route matching. Keep both waits selectable for tests. Check whether critical threads lose too much time at lower frequencies. The compact Lab clock held a common phase with the three-frame limit, but re-entry can shorten the next frame budget. Keep it experimental. Check transitions and end-to-end response before changing the default.

Keep [DXVK pool growth](fold8/STATUS.md#lab-pool) and [buffer order](fold8/STATUS.md#lab-secondary-grid). [Recording selected passes directly](fold8/STATUS.md#lab-primary) cut the volume of new GPU allocations on the command thread by 33–44% on matched stretches. The repeated stock drive had zero long gaps. [Reusing lists by position](fold8/STATUS.md#lab-slots) cut large increases by 65–77%, yet the worst gap on each drive still overlapped kernel reclaim during Turnip allocation. [Binding reports](fold8/STATUS.md#lab-origin) tied three large pauses to growth during the four-target pass. Separate pools left a 92 ms reclaim on a reused secondary. Revisit buffer storage if a shared lifetime can avoid fresh allocations across slots without holding a large reserve per slot. Require a gameplay benefit before adoption. Check for surface changes even if the buffer size stayed the same. Verify the effect on ordinary routes, with lighter tracing and under sustained load. Check the time between **displayed** frames including replaced buffers. Do not trade lower peak CPU time for worse image quality or longer GPU work.

The [short route near goals 16–18](fold8/STATUS.md#lab-shortcut) did not repeat the cluster seen before a thermal stop. Test longer sessions with the usual lead-in. Separate command thread stalls, Render waits and the sustained load. Check [direct reclaim](fold8/STATUS.md#lab-reclaim) on the graphics command thread during a large gap. Compare the [whole-game ordered lift](fold8/STATUS.md#lab-ordered) at sustained load before specializing individual routines.

[PS12 on the road](fold8/STATUS.md#lab-post-road) had more long gaps in two separate launches. [Switching inside each drive](fold8/STATUS.md#lab-blocks) at a stable display phase reduced estimated GPU cycles by 8.2–8.7% without repeating that penalty. Active time barely changed. A [continuous test](fold8/STATUS.md#lab-continuous) also used fewer estimated cycles on common sections, with different clocks and limited overlap. Test PS12 separately from the grid with a common clock policy. Retain the [rainy night](fold8/STATUS.md#lab-wet) and daytime pixel checks. Require at least 5% fewer GPU cycles per displayed frame beyond A/A variation in both orders, comparable clocks and no reproducible worsening in gaps, stability, image or heat. Report active time too.

**Use the phone for the decision that matters most.** Address safety, broken play and invalid measurements first. Then test the main constraint. Use a short reversible trial to bound potential savings, or start warm when only a long session exposes the problem. Keep quality reductions diagnostic. Extend a tool or scene when it changes the decision. Let workers examine completed runs and prepare alternatives while the device is busy.

<a id="learn"></a>
## How to revise the plan

The [first round](fold8/STATUS.md#round-one) exposed two bottlenecks in our process. Repeated launches changed clocks and display phase enough to obscure the changes under test. We also kept repeating an unsuccessful mission with the same controls. Prefer short comparisons in one process with a sham switch when safe. Confirm the result across launches. A failed trial earns a repeat when it can distinguish a new explanation or estimate variation that matters to the decision. Change the method when the same obstacle recurs.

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
| [M0 · host checks passed](fold8/STATUS.md#host-m0) | Trustworthy host checks and a reproducible build | The A1–A3 and B1–B3 host checks pass, including failure and fallback cases. C1 reproduces the package inputs. Remaining device claims are explicit. |
| [M1 · control established](fold8/STATUS.md#lab-control) | Known playable baseline | One identified native build completes the opening IV mission, both cold loads, lifecycle checks and independent control runs (A/A). Record variation, missing coverage and a breakdown of delays. |
| **M2 · active** | Decide which change improves play | A candidate beats A/A variation in both orders, passes [promotion](#promotion) and survives a sustained session. If the control already meets the goals, test it directly at M4. A failed trial earns no performance claim. |
| **M3** | Decide whether to replace a subsystem | If the measured cost justifies it, qualify a [native module](#native) against a simpler alternative. Require safe unload/reuse, differential tests and a whole-session gain. Otherwise retain the simpler path and record what would reopen the question. |
| **M4 · trials** | Sustained play in IV | Run the [sustained test](#sustained) on the integrated candidate. Compare with stock and each parent before promotion. Isolate regressions by disabling or reverting one change at a time. |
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
5. Log CPU time by role, GPU time per pass, clocks, simulation progress, audio failures, memory trend, thermal status and time to the stop threshold. Match starting temperatures using the [current SKIN sensor](fold8/STATUS.md#lab-m1-repeat). Keep the higher of cached and live readings for the safety stop. Use [Perfetto power counters](https://perfetto.dev/docs/data-sources/battery-counters) where available. Separate rail measurements from whole-device battery data. Integrate valid power samples over actual timestamps. Show units, sign, source, sampling coverage and external power state. Report J/min and joules per newly displayed game frame. When unavailable, leave energy unknown. Report every start, stop and failed run, plus the common observation period for unequal sessions.

**Check for throttling.** Compare early and late laps with the same view and demand. Plot time spent waiting, active CPU and GPU work, frequencies, power and thermal status together. A lower frequency with lower demand and on-time delivery can be a success. Look for lost capacity under comparable work and recovery after natural cooling. Keep the cause unresolved if the signals disagree.

<a id="sustained"></a>
### Proposed M4 acceptance test

Use the M1 repeats to set the warm-up interval, route and tolerances before any comparison. A [21-minute drive](fold8/checks/README.md) can test streaming and heat. Keep a second scene outside route tuning. These are provisional targets for the stock-quality profile. Record any revisions before retesting both sides.

- Complete two independent sessions of at least 20 minutes each. Record every attempt, including early stops. Once this passes, extend toward 30 minutes and eventually an hour or more only within [device limits](fold8/STATUS.md#device-rules). Seek a temperature plateau with margin for heavier scenes.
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
4. **Leave Android performance hints off by default.** The [three short drives](fold8/STATUS.md#lab-adpf) showed similar active CPU frequencies with hints off, manual hints and the efficiency preference. The distribution of available frame time differed. Revisit supported [ADPF](https://developer.android.com/games/optimize/adpf) modes at a common display phase with an energy measurement. Update actual critical thread IDs, separate measured CPU and GPU intervals and exclude deliberate waiting. Do not add overlapping core times together.
5. **Observe before adapting.** Every frame classify the late stage. Over longer windows compare thermal status, trend, [forecast headroom](https://developer.android.com/games/optimize/adpf/thermal), frequencies and energy. Handle missing forecasts with available status. Replay the proposed decisions without acting first. Under pressure pause speculative reads and warming, avoid needless menu redraws, then select cheaper proven paths. Only an opted-in mode may reduce world resolution or secondary-view quality. Change one step at a time, restore slowly with hysteresis and honor hard stops immediately. Track oscillations and time at each quality level.

Keep **LibreCity IV · Lab** out of the Samsung game list by default. [Five Fold8 drives](fold8/STATUS.md#lab-booster) showed more missed displays with the Samsung category, including with both limits off and Android in standard mode. Target the work on Main and the workers it waits for. Revisit [Game Booster+ limits](https://galaxystore.samsung.com/detail/com.samsung.android.game.honeyplayplus?cntyCd=IDN) only if a sustained run points to a useful cap. Test one limit at a time on Lab, measure actual frequencies, heat, response and missed displays, then restore and verify the original state. Keep global settings, thermal protection, reference and owner apps intact.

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

**Why does the second descent draw more shadows?** [92 of 118 new casters](fold8/STATUS.md#lab-shadow-objects) already had a drawable at the first snapshot. Use the [CE visibility map](https://github.com/xoxor4d/gta4-rtx/blob/08e228fd69f9a53f2b0ba39049767ae092393e76/docs/rage_visibility_culling.md#per-entity-pipeline) to distinguish changed candidate sets from different cascade boundaries. Track the repeated eight-mesh instances, actual submissions and cost. Preserve off-camera casters and parent transitions. A nonzero drawable field alone cannot prove GPU residency. Check whether [eviction](https://github.com/ThirteenAG/GTAIV.EFLC.FusionFix/blob/b142d82fb045b32851191438950f9438a26b1c16/source/memory.ixx#L306-L308) precedes a request for the same model. Keep guest address pressure, Android reclaim and [the link-pool lock trial](fold8/STATUS.md#lab-link-callers) separate unless the same event connects them. Drop the streaming explanation if the change in residency fails to predict the added work.

1. **Find the actual wait.** Join resource ID and generation to read, decompression, CPU preparation, GPU completion and first blocked use. Keep [FoldStream](fold8/checks/stream_wait.c) for loader waits. A [Win32](runtime/win32/kernel32_shim.c) OVERLAPPED read can still call `pread` inline. If a ready asset first stalls on creation, try a bounded [early upload](https://github.com/ThirteenAG/GTAIV.EFLC.FusionFix/blob/b142d82fb045b32851191438950f9438a26b1c16/source/memory.ixx#L641-L948) with cancellation and normal creation on demand. Check time to control, memory, heat and blocked use against [precache](fold8/STATUS.md#lab-precache).
2. **Predict without reading.** Compare sequential read-ahead with a transition history learned on a different drive. Evaluate timely coverage, useful bytes per predicted byte, excess memory and wrong turns. Then issue bounded hints for immutable ranges only. Give current collisions, mission-critical assets, visible objects and audio priority. Cancel on turn, teleport, interior change, pressure or deadline risk. Stop if total work rises without shorter waits.
3. **Add semantics where justified.** A local index can relate placement, model, textures, LOD, material and first-use range to direction and speed. See [openRAGE's format tests](https://github.com/Two-Play/openRAGE/blob/6640074ab00da960e0b7613494130a9aca1b3640/docs/format-support-gta4.md) and [GTA4Unity's streaming choices](https://github.com/Infinity-Loops/GTA4Unity/blob/c107e46cf8ab4e3d42f9c0bf685f80bb732a3609/Assets/Scripts/IVUnity.ECS/Systems/StreamingDecisionSystem.cs). Key derived data by game, episode, input content, mod set and converter version. Cap space and fall back to original files on mismatch. Prepare geometry or alternative texture layouts only for proven repeat work and supported formats. Keep caches private.
4. **Change I/O semantics last.** If the consumer still blocks, study [the Y700 queue](https://github.com/haha2345/gta4-recomp/blob/e04c7b0d9f36527ff01d96286194d58d5df70498/runtime/win32/kernel32_shim.c#L4818-L4942). Change ReadFile, GetOverlappedResult, completion, handle ownership and shutdown together. Test missing events, canceled work, EOF, short reads, errors, close/reuse, a full queue, out-of-order results and shutdown before signaling. Never report success while pending. Retain the synchronous fallback before admitting a request.

<a id="graphics"></a>
## Rendering without losing the look of IV

**Rare visual audit.** Only after a major milestone, Core occasionally looks at a few matched frames or short clips from the main IV campaign alongside a trusted reference. Use comparable scene, camera, weather, lighting and settings. A previous LibreCity build alone can hide a longstanding defect. Judge the overall look and movement, then texture detail, shadows, lighting, reflections and draw distance. If no comparable reference exists, note that limit in the existing log. No schedule, per-change checklist or separate report.

The [M1 audit](fold8/STATUS.md#lab-visual) found that High textures alone restore nearby asphalt detail at a matched intersection. When a comparable parked-car view is available at a future milestone, check it from the same distance and angle. Preserve existing player settings.

**If postprocessing is expensive.** Test the [PS12 specialization](fold8/checks/gpu_shader_post.py) behind one switch in the same APK. The [earlier three frames](fold8/evidence/gpu-post-check.csv) matched. The [drive comparison](fold8/evidence/gpu-triples.csv) has only four windows matched for speed and GPU frequency, about 6.8 seconds per variant. Those rows do not identify the active shader.

Verify the exact program, inputs and `c79.w = +1` before selecting it. Count activations and return to the original shader on any mismatch. Separate image readback from timed runs. Compare output channels, final and subsequent frames, camera cuts, headlights, rain, interiors, exposure, focus, changed materials and switching back. Track variant count, misses, GPU time and energy. Only then extend dependency analysis to expensive output channels using dxbc-spirv and SPIRV-Tools.

| Area | Work to authorize after attribution | Proof or reason to stop |
| --- | --- | --- |
| FoldDepth and queries | Cover [partial or wrong-device clears #2](https://github.com/LibreCityIV/LibreCityIV/issues/2). Compare the [bridge](runtime/d3d9_bridge/dxvk_backend.cpp) against [DXVK EVENT and OCCLUSION completion](https://github.com/doitsujin/dxvk/blob/19ed75f1c86109b3a4b9dddf1937d12fc32230e3/src/d3d9/d3d9_query.cpp#L129-L226). Measure repeated polls, forced submission and stale answers. | All four cascades stay ambiguous in both invalid cases. Compare depth, stencil, color and future visibility. Synthetic ready results cannot certify GPU completion. |
| Secondary views | [Road snapshots](fold8/evidence/scene-passes.csv) give groups 19 and 21 a combined 545 draws. Test water and environment reflections as hypotheses against [FusionFix](https://github.com/ThirteenAG/GTAIV.EFLC.FusionFix/blob/b142d82fb045b32851191438950f9438a26b1c16/source/reflectionmsaa.ixx#L403-L455). | Join frame, phase, view matrix, program, texture generation, mip and first reader. Compare CPU preparation and GPU cost separately at the shore, looking away, at a mirror and in wet traffic. Never skip from matching dimensions or counts. |
| Shadows and geometry | Reuse unchanged static candidate lists first. Keep dynamic casters. Test [shadow indices](https://github.com/zeux/meshoptimizer) and conservative depth culling in observation mode. Keep the four-sample High reduction. A [direct atlas](https://github.com/ThirteenAG/GTAIV.EFLC.FusionFix/blob/b142d82fb045b32851191438950f9438a26b1c16/source/shadows.ixx#L261-L462) must reproduce it before a timing trial. A single central sample changed 63 of 65 thin-strip positions in a host test. | Invalidate on view, light, animation, weather and load changes. Include offscreen casters, moving vehicles, wires and cutout foliage. Reducing tile resolution, changing comparisons or reusing stale views is a quality option. |
| FoldBatch | Keep the 1024² guard. [High changes buffer bindings at every candidate boundary](fold8/STATUS.md#lab-batch-bound). Look for redundant submissions before D3D9. | Reopen packing with evidence for safe geometry reuse. Compare [stage CPU per saved draw](https://github.com/LibreCityIV/LibreCityIV/issues/4) alongside memory and whole-frame CPU. [Earlier batching](fold8/evidence/README.md) saved 25.37% of draws at +0.705 ms of render CPU. |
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
* **Input and camera.** Follow each gamepad event through one consistent XInput snapshot, guest consumption and first visible response. Separate injected input from physical gamepad evidence. Verify remapping, vibration, coordinates, aspect and safe areas on each display, rotation and resume. Test unbuffered delivery and sampling the latest stick position separately. Preserve all button transitions and relative events. Check aiming, steering, menus, a tight courtyard and camera collision. Keep scripted views and manual aim authoritative. A later camera update must agree with culling, shadows and reflections.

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

**Use the shortest test that exercises the real behavior.** Measure performance on repeatable in-game routes with stock vehicle AI ([FoldDrive](runtime/win32/fold8_drive.h)). Script collisions, shots and explosions separately and check the effect against a control. For missions, let IV's own tasks and script advance from a copied checkpoint. Trigger the next action on the observed state, keep genuine failure paths and stop on a timeout. Never set progress or rewards. Automate saving and cold loading through normal game paths and verify the resulting state.

Replay recorded controller events through the normal input path and check their effects. Reserve [remote manual input](fold8/STATUS.md#lab-campaign-control) for a menu, a button or another short response. A human judges feel on a physical pad.

| Check for the original IV campaign | Evidence needed |
| --- | --- |
| Start and progression | Build hash, campaign and scene. For IV repeat [The Cousins Bellic](fold8/evidence/iv-mission.csv). Confirm a voiced mission, driving, combat, interior transitions and later checkpoints in IV. Record progression gaps and full playthrough status separately. |
| Persistence | Create an autosave and load it in a fresh process. Create a manual slot, restart and load with only that copied slot present. Verify the actual mission state and player control after each load. Process IDs, a slot header and a rendered menu alone cannot establish progress. |
| Lifecycle and comfort | Physical gamepad across walking, aiming, driving and menus. Check audio, suspend, restoration, both screens, orderly quit, relaunch and a sustained drive. Exercise the fallback for every enabled feature. |
| Portability | Independent clean checkout, [input validation and packaging](docs/build.md), clear rejection of unsupported inputs, private build manifest and a documented path back. Test another device before claiming it. |

**Dependencies.** Keep [pinned sources](fold8/checks/android_sources.txt), [native manifests](fold8/checks/native_inputs.py) and [APK checks](fold8/checks/apk.py) reproducible. Compare one toolchain, library, upstream patch or driver at a time. Include stable and preview candidates with a reason to test each. Check usage on the actual path before upgrading. Treat external code as design references until reuse terms and compatibility have been checked.

**Driver comparison.** Keep Turnip hash enforcement in the normal APK. Build a separate diagnostic profile for the system Vulkan driver and alternative Turnip A8xx versions. Separate [loader selection](android/app/src/main/cpp/adreno_driver.cpp) from the [DXVK window and clock patches](tools/android/apply_dxvk_android_patch.py). Run each driver in a fresh process with its own compatible caches. Record the actual loader, version and library identity. Extend the [memory probe](fold8/checks/map-caps.c) with depth and BC texture formats, queries, rotation, actual presentation, image checks and teardown. Keep the known path on failure.

### Recording a result

Start with `python3 -B tools/check.py`. Run [targeted checks](fold8/checks/README.md) and `python3 -B fold8/checks/verify.py` on a prepared Mac, adding `--host` for native probes. State what skipped. After each series update the log with revision, variant, environment, conditions, outcome, rejected attempts, remaining risk, rollback and the next question. Keep only sanitized evidence.

Resolve [permissions](notices/README.md) per component before redistribution. Keep private game inputs, generated code, archives, saves, keys, user data and build products out of Git. A public package and a release date remain separate decisions.

<a id="team"></a>
## Working in parallel

Specialties define who edits shared files. Anyone can challenge Core, change the proposed task or recommend retiring their own work. Core checks boundaries for duplicate caches, conversions and copies, guest crossings and competing schedulers. Test combined changes for latency, heat and memory against each parent. Use one writer per short-lived branch, this plan for priorities, Git for code and the [log](fold8/STATUS.md) for decisions.

### Who owns each result

| Role | Ongoing decisions | Work and shared files |
| --- | --- | --- |
| **core** | Choose priorities, integrate, check interactions and decide what ships. | Own the phone, signed APKs, JNI, MainActivity, shared drive and CMake files, plan and log. |
| **performance** | Explain frame delays, heat, clock limits, energy and observer cost from traces. | Analyze Perfetto and system counters. Own frame timing including the DXVK limiter. |
| **runtime** | Use CPU profiles to remove costly work across game and translation boundaries. | Build and validate ARM64 and PGO variants. Own Win32, allocation, streaming, native modules and the lifter. |
| **graphics** | Find avoidable work across the whole pipeline and check fidelity. | Analyze authorized frames, GPU traces and resources. Build DXVK variants. Own other DXVK patches, the D3D9 bridge and graphics probes. |
| **benchmarks** | Determine whether the intended workload occurred and comparisons are valid. | Own repeatable drives, scripted action, mission transitions, input replay and holdout scenes. Check actual runs, including misses, against controls. |

Read authorized, finished measurements directly. Keep private inputs read-only, scope traces to IV and use a separate private folder for each build and analysis. Share the conclusion and the decisive evidence in the same chat. Core spot-checks results. Continue with the next useful experiment without waiting for a new assignment. Drop a line of work when its best plausible outcome would not change the build. While blocked, look for a larger independent opportunity.

**Core and four specialist chats** use separate worktrees. Core alone runs the phone. Start with two repeats of the same build. Check the event in game state, its timing, the camera and the amount of work. Keep misses and failures visible. Simplify a noisy scene before adding explosions, gunfire or combined action. Hold out a different scene from profiling and tuning. Keep ordinary driving and campaign checks independent.

With four agents including Core, Core covers Benchmarks. With three, Core also covers Performance. Change assignments as evidence changes. When one task stalls, keep its risk visible and continue the independent work. Ask a reader to try to disprove an important result.

**Shared frame data.** Reuse [SurfaceFlinger events](fold8/checks/sf_frames.py) and [existing app records](fold8/checks/present.py) on this device. Check the [clock and frame mapping](fold8/STATUS.md#lab-road-clock) before joining them. Keep the 50 ms boundary case, dropped frames and reused numbers after a surface restart in coverage. Add a new producer only for a demonstrated gap.

<a id="team-start"></a>
### Start or resume a round

Start from a clean, committed revision. **For separate Codex chats with their own worktrees**, check `git worktree list`, `git status -sb` and the shared base. Give each chat its role and one observable result. A message with the exact commit, checks and limitations is enough. On resumption verify the previous writer has stopped, inspect the diff and repeat the last check. Never edit another worker's checkout.

**For manual setup**, the optional `tools/team.py` helper needs only Git and Python. Pick an unused directory outside every checkout, under an existing parent.

```sh
python3 -B tools/check.py
python3 -B tools/team.py start "$HOME/lc-m0a" --agents 5
python3 -B tools/team.py start "$HOME/lc-m0a" --agents 5 --apply
python3 -B tools/team.py status "$HOME/lc-m0a"
```

The first `start` previews the layout. Only `--apply` creates local branches `team/lc-m0a/<role>`, worktrees and local metadata. The default remains four including Core. Use `--agents 5` for the additional benchmarks tree or `--agents 3` to omit both performance and benchmarks. This does not open chats, install anything, push or merge. Open one chat per role in the corresponding directory. A single coordinator can also assign those directories to workers explicitly. Confirm the working directory and branch before edits. Never edit another worker's checkout.

In a helper-created round, `status` checks branch state and flags missing trees after an interrupted start. Verify ownership and revisions before reattaching a branch. Leave ambiguous work intact. An optional local `note` replaces the prior note and records the commit automatically. Keep private data out.

### Review one result at a time

1. **Worker.** Keep changes focused. Check new files explicitly since `tools/check.py` uses the Git index. Run the [required checks](#release). Send the clean revision, tests, risks and rollback in chat or use `python3 -B tools/team.py note --submit "Result, checks, risks, rollback"` in a helper-created round. Identify any further change by its own revision.
2. **Core.** Inspect the diff and resolve any `CHECK` warnings first. `REVIEW` identifies a submitted commit. It does not certify tests. Merge one reviewed SHA at a time from a clean tree with `git merge --no-ff --no-commit <sha>`. Check the combined diff and tests before committing. Abort a failed pending merge. For a later regression, disable the switch or revert the merge with the verified core parent.
3. **Next step.** [Reconsider the next task](#learn). If needed, start from the accepted core SHA. Reproduce C1 independently in a fresh checkout before M1. Keep each worktree until its owner confirms all edits and evidence are accounted for.

`status` returns 0 for no flagged paths, 1 for paths to review and 2 for an incomplete check. `ANCESTOR` means a commit is in core history, even after a revert. Squashing and cherry-picking break that tracking.

### Resource limits and the next milestones

- Run lightweight tests in parallel. Give each job its own private `WORK`, temporary files, dependency build, output, profile and explicitly selected lift inputs outside Git. Share only immutable, verified inputs such as the source archive cache. Schedule one heavy build or timing run at a time on a resource-constrained Mac.
- Core builds a comparison series sequentially with the same private signing identity. The [packager](fold8/checks/apk.py) generates a key in a fresh output directory. Archive each result privately before the next build. Record the SHA, APK hash, actual feature states and driver. No worker installs a fixture or reserves a phone.
- M1 has one appointed device operator following the [device rules](fold8/STATUS.md#device-rules). A role or note grants no device reservation. Freeze both manifests, scenario, analysis version and acceptance limits for the whole series. A shared runtime change needs a fresh control. An analysis change needs reprocessing both sides from complete raw data or a repeat.
- During M1–M3, other roles can build isolated experiments while the operator compares one factor. At M4 test stock, each parent and the pair. If the combination fails, keep the known good parent and isolate the interaction. At M5 reproduce the chosen revision without relying on a worker's cache, chat or private build directory.
