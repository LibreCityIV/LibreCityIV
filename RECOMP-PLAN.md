# Roadmap

[What has run](fold8/evidence/README.md) · [Current work](fold8/STATUS.md) · [Open tasks](https://github.com/LibreCityIV/LibreCityIV/issues) · [Design](ENGINE-PLAN.md)

The goal is to play GTA IV and both episodes offline on Android ARM64 with the atmosphere and mechanics of the PC Complete Edition. A steady 30 FPS after warm-up is the first target. The Fold8 is our reference device. Compatibility elsewhere needs reports.

## Now · mods and engine

- **Weather and motion.** Compare [gusts and footstep ripples](fold8/mods/README.md) separately on wet and dry surfaces. Keep the original recovery from falls while testing movement probes.
- **Mod compatibility.** Reproduce one fix on the original game, check it with other changes enabled and measure the cost. Track FusionFix work separately until individual changes pass those checks.
- **Rendering.** Identify the source of long frames before changing draw scheduling. Keep the same shadows and visibility at each step.

## What to verify first

1. **Another checkout.** Run the [portable checks](CONTRIBUTING.md), then [build the Android fixture](docs/build.md). Record the revision, OS, tool versions and first failed stage. A fixture proves packaging only.
2. **Another trip home.** With a private build, repeat the [mission and save test](fold8/evidence/README.md) on current code with optional effects off. Record both cold starts, audio, input, pause/resume and clean shutdown. One failed reload blocks promotion.
3. **Account for the long frames.** Repeat the same drive twice with the same build to measure variation. Then alternate builds in both orders. Match camera, route, graphics, warm-up and temperature. Report displayed p95/p99, gaps over 49.9 ms and their denominator, missed frames and stalls. Keep rejected runs and explain why.

These steps can advance in parallel. [Issues](https://github.com/LibreCityIV/LibreCityIV/issues) hold the individual tasks. Update this page when a milestone changes.

## Next · make a dependable game

| Question | Evidence needed before calling it ready |
| --- | --- |
| Can a player keep a campaign? | Progress through more missions, save and reload after restarts, recover from backgrounding, interrupt a write safely. Track IV, TLAD and TBoGT separately. |
| Can a player control it? | Check walking, driving, aiming and menus on controller and touch. Repeat across rotation, fold and resume. Record device and driver for each result. |
| Can it hold a steady pace? | Sustained warm drives at matched quality, with improvement beyond repeat noise. Check for thermal slowdown, audio gaps, memory growth and gameplay changes. |
| Can someone else reproduce it? | Independent clean setup, understandable failure for an unsupported EXE, reproducible build inputs and a documented way back. Resolve distribution terms before a public package. |

## Experiments and deferred work

| Area | Decision |
| --- | --- |
| FoldProfiler, FoldDepth and FoldInputs | Use for frame timing, depth analysis and diagnosing individual frames. Measure overhead separately. |
| FoldBatch | Keep opt-in. Matching shadow maps and fewer draws came with higher CPU time in [one test](fold8/evidence/README.md). Require a measurable end-to-end benefit. |
| Rain gusts and footstep ripples | Keep independent switches off by default. Check the same scene twice before judging a change. [Scene notes](ENGINE-PLAN.md). |
| Mod compatibility and selectable extras | Experimental work continues separately. Validate one feature at a time against the clean game. [Selection rules](fold8/mods/README.md). |
| FoldPipeline, replacing the renderer, crowd or physics systems | Deferred. Revisit only when measurements or a reproducible gameplay defect isolate a problem that smaller changes cannot fix. |
| Winlator installer | Retired. Historical 150 measurements remain a reference. |

There is no release date. A result can move from experiment to default after independent reproduction, a regression test, a comparison at matched quality and a way to restore stock behavior.
