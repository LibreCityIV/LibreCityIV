# Android ARM64 test results

[Current milestone](../../RECOMP-PLAN.md#first) · [Experiment log](../STATUS.md) · [Motion & Physics on Mac](motion.md)

<a id="lab"></a>
## 26 December 2026 · 30 FPS with a 150 ms hitch

One of four drives lasted the full 21 minutes. Over 8.27 km, [long04](../STATUS.md#lab-21) averaged **29.999 new frames per second**. At 30 FPS the next frame is due in 33.33 ms. The 99th percentile (p99) was 33.33 ms, yet the longest wait was **149.68 ms**, about four and a half frame intervals. The surface temperature reached **44.8 °C**, just 0.2 °C below the stop threshold.

**Image quality.** The completed drive used Low textures and 2× filtering. At a [Hove Beach intersection](../STATUS.md#lab-visual), switching only textures to High brought back the grain of the asphalt, wear on road markings, brickwork and lettering. A [short drive on High](../STATUS.md#lab-high) averaged 30.00 FPS with one long gap in 5,098 intervals. Only 29 moving windows matched by position, speed, heading and goal out of 42 on Low and 52 on High. The cost of High over a full session is still open.

**GPU work.** In [two separate shader tests](../STATUS.md#lab-blocks), the GPU used about 8% fewer estimated cycles per displayed frame. It ran at lower clock speeds for nearly the same amount of time. Energy savings remain unverified.

**Test setup.** GTA IV Complete Edition 1.2.0.59, offline on one Galaxy Z Fold8. The completed run used [IV Lab `449e9bd`](../STATUS.md#lab-combination), APK `072ad5ddeab8`, with experimental frame timing and PS12 shader changes enabled together. Other devices need their own [compatibility reports](../../CONTRIBUTING.md). APK IDs are SHA-256 prefixes. The current checkout has not been through the entire sequence.

### Four attempts on the same route

All four used Clip Capture off. Display time covers the measured windows. Thermal stop times run from launch. Starting temperatures, traffic, builds and timing varied, so the longer run cannot establish a cooling benefit.

| Attempt and source | Display time | Gaps over 49.9 ms / intervals | Longest gap | Outcome |
| --- | ---: | ---: | ---: | --- |
| [long01](../STATUS.md#lab-long) · `e04b2d6` | 530.37 s | 4 / 15,911 | 62.48 ms | Car stuck on the route. The display continued to update. |
| [long02](../STATUS.md#lab-heat) · `f0d1481` | 560.97 s | 2 / 16,829 | 54.17 ms | 45 °C, thermal status 3 at 625.46 s |
| [long03](../STATUS.md#lab-continuous) · `ce5ac5780` | 821.10 s | 18 / 24,633 | 133.07 ms | 45 °C, thermal status 3 at 889.72 s |
| [long04](../STATUS.md#lab-21) · `449e9bd` | 1,240.99 s | 33 / 37,229 | 149.68 ms | Completed. Peak 44.8 °C, status 2. |

Five gaps in long04 exceeded 66.5 ms. Android replaced one buffer. The audio DMA underrun counter rose from 1 to 15. Audible impact and energy use are unknown. The [Mac playback fix](../STATUS.md#lab-dma) addresses a separate defect. The [proposed sustained test](../../RECOMP-PLAN.md#sustained) calls for two independent sessions at the chosen quality.

### CPU and GPU trade-offs

* [PS12 shader](../STATUS.md#lab-blocks) · Alternating variants within two drives reduced estimated GPU cycles per displayed frame by 8.20% and 8.72%. Clocks fell and GPU active time barely changed. Earlier [separate launches](../STATUS.md#lab-post-road) had more long gaps with the change.
* [DXVK waiting](../STATUS.md#lab-road-sleep) · Sleeping to the deadline reduced process CPU time per display interval by 2.59% and 8.50% in two comparisons. Long gaps increased in both orders and the matched route coverage fell short.
* [Direct command recording](../STATUS.md#lab-primary) · On matched stretches the command thread allocated 44% and 33.5% fewer bytes in the two orders. Two rotations invalidated the original reverse control, six05. Its repeat, six06, had zero long gaps with the stock path. Lower allocation volume has yet to improve frame delivery consistently.
* [Samsung game classification](../STATUS.md#lab-booster) · The classified runs had many more gaps. Device settings were restored.

<a id="repeats"></a>
### Why repeat a drive on the same build?

Run `python3 -B fold8/evidence/report.py --lab` to reproduce two pairs from [the short-drive export](lab-drive.csv). Compare within each pair. The command checks the recorded build, settings and interval totals. It reads summary statistics from the export. The raw traces are private.

* [M1 control](../STATUS.md#lab-control) · r2road03 and r2road04 each had one 50 ms interval in 5,100. Both averaged 30.00 FPS over 170 seconds. They travelled 939.5 and 724.4 m. The planned 100–750 m comparison failed. The exploratory 100–600 m comparison matched 25 windows out of 38 and 33.
* [Earlier repeats](../STATUS.md#lab-m1-repeat) · mroad02 and mroad03 also averaged 30.00 FPS with a 33.33 ms p99. One had 16 gaps over 49.9 ms in 5,101 intervals. The other had 6 in 5,100. Only 34 of 44 moving windows matched by position and speed.

The first 42 short drives used 12 APKs. Four had Clip Capture on and 38 had it off. The next three entries cover the two M1 controls and the combined trial, comb01. Long drives and special diagnostic routes are documented separately. Some commit IDs identify local experiments outside this branch's history. The export alone cannot reproduce those APKs.

<details>
<summary>How to read the three Lab CSV files</summary>

[Parked presenter wait](lab-wait.csv) · [conditions and interpretation](../STATUS.md#lab-sleep). A uses DXVK sleep, B waits on the absolute deadline. Same parked protocol as below. Divide the intersection of Lab Running time and the first-to-last display range by `n` displayed intervals. This gives CPU milliseconds per displayed interval by thread and for the process. `frame_ready_ms` uses state R for the presenter. `r` counts overlapping R spans and `r*_us` describes their durations. Spans include preemption. `drift_ns` is the range of the MONOTONIC offset and `loss` sums absolute Perfetto data loss counters.

`shown` includes the first endpoint. Stage quantiles use the same numbered buffer across Queue, Acquire, Latch and display. `queue_as_ready` counts third latency timestamps that match Queue. `queue_before_prev_shown` counts arrivals before display of the previous numbered buffer. Stage intervals do not include input sampling.

[Parked PS12 comparison](lab-park.csv) · [conditions and interpretation](../STATUS.md#lab-post). Each row covers 100 consecutive windows starting five seconds into the parked view, with Clip Capture off. A uses the original shader and B allows the center variant. `ps12_min` is the last logged cumulative count for the process. `trace` indicates a deep system trace. Skin readings in °C and maximum Android thermal status cover the entire process. Vehicle counts use the median of 1,700 observations in the display window.

The [road reader](../checks/road.py) weights GPU frequency by measured busy time. Divide the sum of busy microseconds times MHz by a million and by the displayed interval count for Mcycles per display. `first_mcycles` and `second_mcycles` use the two halves separately. `gpu_active_ms_per_display` divides summed busy time by the same count. These device counters include other GPU users. They do not measure shader duration or power.

Read [lab-drive.csv](lab-drive.csv) with the [build and limitations](../STATUS.md#lab-replay). One row is one fresh process. The probes all include FoldProfiler and SurfaceFlinger polling. `sched` adds Perfetto scheduling. `cpu+sched` also samples the main thread. `ft+wait` uses FrameTracer, scheduling and switch samples. `ft+cpu` in [Drive 12](../STATUS.md#drive12) replaces switch sampling with periodic CPU samples. `ft+sched` in the [repeated drives](../STATUS.md#lab-road-clock) records FrameTracer and scheduling without stack samples. `ft+mem` also records [GPU process memory](../STATUS.md#lab-no-timing). In [secondary recording](../STATUS.md#lab-secondary-grid), `ft+cpu+mem` adds periodic samples and `ft+wait+mem` adds blocking switch samples to the GPU memory trace. Compare the instrumented runs separately. The [fence check](../STATUS.md#lab-fences) shows that the third latency field can reflect Queue, so treat readiness columns as proxies unless independently confirmed.

* Read the [cue01–05 policy table](../STATUS.md#lab-cue) before pooling identical APKs. A startup marker changed frame timing. The [in-process PS12 switches](../STATUS.md#lab-blocks) use separate segments because a single `ps12_center` flag cannot represent both variants.
* `skin_start_c` and `skin_max_c` use the highest SKIN reading in each Android thermal service dump for the safety check. The service can retain a higher cached temperature after cooling. Use [current sensor readings](../STATUS.md#lab-m1-repeat) for matching starts when available.
* `drive_m` sums successive 3D distances across the first 190 s. For the shorter display window, [cadence](../checks/cadence.py) deduplicates overlaps and [road](../checks/road.py) compares readiness and requested time with the previous display plus 1/30 s. `excess_long_ms` sums the excess over 1/30 s in gaps longer than 49.9 ms. Short catch-up frames do not cancel it.
* `meter_skew_max_ms` is the maximum absolute difference between the resource sample and the last display at each boundary, using [same-boot clock snapshots](../checks/drive_motion.py). Empty moving counts mean the clock or motion check did not qualify.
* The last six columns cover Clip Capture off. `absolute_sleep` and `ps12_center` mark observed activation in the process log. [Clock probe](../checks/clock_probe.py) gives median `request_to_show_ms` from the requested timestamp to actual display, excluding the initial endpoint. Input and queue latency need independent timestamps. The last three columns use the same device counters as the parked runs. They cover the full 170 seconds, including stops in traffic.
* For consecutive [Present records](../checks/present.py) on one thread, take elapsed time from the end of diagnostics to the next entry and subtract the thread CPU time over the same span. Include only complete spans inside the display window. `off_cpu_gt_refresh` counts residuals above 1/60 s. Sleep and runnable time both contribute. The counts do not map individual Presents to displays.

</details>

## 22 December 2026 · earlier comparisons

<a id="reference"></a>
### Frame pacing against Reference 150

Reference 150 ran the Windows build under translation on the same phone. Both runs had a 30 FPS cap. The native ARM64 build (`c041da70`) averaged 29.56 FPS and Reference 150 averaged 29.99. Android recorded more long gaps between displayed frames on the native build.

| Build | Gaps over 49.9 ms / all intervals | Share |
| --- | ---: | ---: |
| ARM64 | 69 / 2,013 | 3.43% |
| Reference 150 | 25 / 2,047 | 1.22% |

One drive per build gave 40 pairs of moving windows on the 100–750 m stretch. Midpoints matched within 10 m. Speed, traffic and camera angles differed. This short comparison cannot establish sustained speed or isolate the cost of recompilation.

Run `python3 -B fold8/evidence/report.py` from the repository root to reproduce the table. The [script](report.py) checks the totals against three distance bands in the [exported summaries](deep-pairs.csv). The raw traces are private.

The [scheduler report](../checks/deadline_runqueue.py) now supports `--deadlines`. Check [which events reflect buffer readiness](../STATUS.md#lab-fences) before attributing a missed frame.

### Fewer draw calls cost more CPU time

On build `2fa9ac06`, FoldBatch combined shadow draws. [All 12 shadow maps](engine-shadow.csv) matched across three frames. That check covers only the shadow passes. In a separate [fixed-camera test](engine-plain.csv), batching removed 349,581 of 1,377,742 D3D9 draws (25.37%). Mean render-thread CPU time between Present calls rose from 14.725 to 15.430 ms. Each mode contributed 480 frames and 476 within-block intervals across two A–B–B–A cycles. No display or battery gain was established.

Which stage costs the most per draw saved? [Extend the batch report using synthetic data](https://github.com/LibreCityIV/LibreCityIV/issues/4).

A separate [control run](integrated-runs.json) without profile-guided optimization (`ba54bf67`, entry `control`) stopped showing new frames in windows 36–42. The last telemetry frame was 4,413 and shutdown timed out. The cause remains unknown.

<a id="mission"></a>
## Regression notes

* **22 December · `765d91f1`.** [31 checkpoints](iv-mission.csv) covered the opening mission with an Xbox controller, dialogue and radio, both cold loads and a return from the home screen. No mods, touch, folding, later missions or episodes in this test.
* **26 December · [M1 control](../STATUS.md#lab-r2).** [m15–m17](../STATUS.md#lab-first-save) on `0d9bc27` (APK `63b3ee045efb`, Clip Capture off) covered the opening mission, separate cold loads of the new autosave and manual slot, and suspend/resume. [Earlier attempts](../STATUS.md#lab-campaign) ended without a new autosave. The input test program crashed on exit after the game stopped cleanly. Both reloads ran without it. Physical controller, full touch coverage, folding, audible playback and later missions remain unverified on this build.
* **Recovery and exits.** On [`59aa821`](../STATUS.md#lab-save-retry), a failed overwrite preserved the original slot and a warning remained until a successful retry in another slot. An [exit rollback](../STATUS.md#lab-exit-default) reproduced a timeout. The [foreground freeze](../STATUS.md#lab-off) remains unexplained.
