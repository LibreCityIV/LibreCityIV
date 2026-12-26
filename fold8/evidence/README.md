# What ran on a Galaxy Z Fold8

**GTA IV Complete Edition 1.2.0.59 · Android ARM64.** These were separate offline tests on one phone. Each short APK ID is the start of a SHA-256 hash. The current checkout has not been through the entire sequence.

## 26 December 2026 · isolated Lab runs

[Parked PS12 comparison](lab-park.csv) · [conditions and interpretation](../STATUS.md#lab-post). Each row covers 100 consecutive windows starting five seconds into the parked view, with Clip Capture off. A uses the original shader and B allows the center variant. `ps12_min` is the last logged cumulative count for the process. `trace` indicates a deep system trace. Skin readings in °C and maximum Android thermal status cover the entire process. Vehicle counts use the median of 1,700 observations in the display window.

The [road reader](../checks/road.py) weights GPU frequency by measured busy time. Divide the sum of busy microseconds times MHz by a million and by the displayed interval count for Mcycles per display. `first_mcycles` and `second_mcycles` use the two halves separately. `gpu_active_ms_per_display` divides summed busy time by the same count. These device counters include other GPU users. They do not measure shader duration or power.

Read [lab-drive.csv](lab-drive.csv) with the [build and limitations](../STATUS.md#lab-replay). One row is one fresh process. The probes all include FoldProfiler and SurfaceFlinger polling. `sched` adds Perfetto scheduling. `cpu+sched` also samples the main thread. `ft+wait` uses FrameTracer, scheduling and switch samples. Compare the instrumented runs separately. The [fence check](../STATUS.md#lab-fences) shows that the third latency field can reflect Queue, so treat readiness columns as proxies unless independently confirmed.

* `drive_m` sums successive 3D distances across the first 190 s. For the shorter display window, [cadence](../checks/cadence.py) deduplicates overlaps and [road](../checks/road.py) compares readiness and requested time with the previous display plus 1/30 s. `excess_long_ms` sums the excess over 1/30 s in gaps longer than 49.9 ms. Short catch-up frames do not cancel it.
* `meter_skew_max_ms` is the maximum absolute difference between the resource sample and the last display at each boundary, using [same-boot clock snapshots](../checks/drive_motion.py). Empty moving counts mean the clock or motion check did not qualify.
* For consecutive [Present records](../checks/present.py) on one thread, take elapsed time from the end of diagnostics to the next entry and subtract the thread CPU time over the same span. Include only complete spans inside the display window. `off_cpu_gt_refresh` counts residuals above 1/60 s. Sleep and runnable time both contribute. The counts do not map individual Presents to displays.

## 22 December 2026 · earlier builds

## The first mission and two cold starts

The player drove Roman home in *The Cousins Bellic* with an Xbox controller and heard dialogue and radio. After a full restart the game loaded the new autosave. The player saved at the bed, quit again and loaded with only the manual save present. Returning from the home screen also worked. The [31 checkpoints](iv-mission.csv) cover the main campaign without mods on build `765d91f1`. Touch controls, folding, later missions and both episodes remain outside this test.

## Why frame pacing matters

Both runs had a 30 FPS cap. The average was 29.56 FPS on ARM64 (`c041da70`) and 29.99 on Winlator 150. Android recorded more long gaps between displayed frames on ARM64.

| Build | Gaps over 49.9 ms / all intervals | Share |
| --- | ---: | ---: |
| ARM64 | 69 / 2,013 | 3.43% |
| Winlator | 25 / 2,047 | 1.22% |

One drive per build gave 40 pairs of moving windows on the 100–750 m stretch. Midpoints matched within 10 m. Speed, traffic and camera angles differed. This short comparison cannot establish sustained speed or isolate the cost of recompilation.

Run `python3 -B fold8/evidence/report.py` from the repository root to reproduce the table. The [script](report.py) checks the totals against three distance bands in the [exported summaries](deep-pairs.csv). The raw traces are private.

Can the [scheduler report distinguish a late buffer from a late presentation request](https://github.com/LibreCityIV/LibreCityIV/issues/5)?

## Fewer draw calls cost more CPU time

On build `2fa9ac06`, FoldBatch combined shadow draws. [All 12 shadow maps](engine-shadow.csv) matched across three frames. That check covers only the shadow passes. In a separate [fixed-camera test](engine-plain.csv), batching removed 349,581 of 1,377,742 D3D9 draws (25.37%). Mean render-thread CPU time between Present calls rose from 14.725 to 15.430 ms. Each mode contributed 480 frames and 476 within-block intervals across two A–B–B–A cycles. No display or battery gain was established.

Which stage costs the most per draw saved? [Extend the batch report using synthetic data](https://github.com/LibreCityIV/LibreCityIV/issues/4).

A separate [control run](integrated-runs.json) without profile-guided optimization (`ba54bf67`, entry `control`) stopped showing new frames in windows 36–42. The last telemetry frame was 4,413 and shutdown timed out. The cause remains unknown.
