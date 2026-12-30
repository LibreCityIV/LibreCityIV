# Repeat IV traffic and check the first descent

Use the [Lab protocol](../STATUS.md#lab-lap-use) and [device rules](../STATUS.md#device-rules). Core stages exactly `lap21` (five bytes) as the private `fold-drive` request, following the [sustained drive procedure](README.md). Empty and `21min` requests keep their original routes. Use a fresh process for each run, base IV, High, gamepad and Clip Capture off on the isolated copy.

The car drives to goals 0 through 6, then repeats 2 through 6 for the rest of the 21 minutes. Only 6 → 2 changes. Each arrival still requires a horizontal distance below 23 m. The existing traffic task, physics, lights and retries stay active. Each 23 m displacement resets a travel deadline. After 78 s without one the driver fails even if the wheels spin or the lights cycle.

## Host checks

```sh
python3 -B fold8/checks/lab_laps_test.py
python3 -B fold8/checks/lab_laps.py "$A1"
python3 -B fold8/checks/lab_laps.py "$A1" "$A2" --training "$TRAIN"
python3 -B fold8/checks/lap_display.py "$A1"
```

Each folder needs the collected `fold-drive.csv` and matching `fold-drive.result`. Keep all failures, hangs, thermal stops and incomplete attempts in session results. Only complete drives qualify. Stop the series if the return blocks or changes the approach. Verify independent processes, profile provenance, camera and clean exit separately. The shorter circuit can change cache pressure.

* **Route.** Require consecutive polls 240 to <500 ms apart. Compare the first and last complete visits to goals 4–6. The last must finish in the final five minutes, with the same visit number in both runs. The unfinished leg must fit the slowest prior traversal of that leg plus 78 s. Keep the full speed-based stop and light history in `drive`.
* **Motion.** Match disjoint 1.7 s windows starting after the initial 190 s, one goal per window, no active stop signal, speed and horizontal progress ≥0.65 m/s. Require differences ≤10 m, ≤3 m/s and ≤10° throughout each window. Check both endpoints and every relative poll time from either drive by linear interpolation. Use midpoint distance to break ties. Match at least 50 windows in order, at least 10 per goal and two thirds of the larger moving set.
* **First descent.** Supply `--training` once for **each actual 190 s training drive**. Without these records `holdout` stays null. Use the first observed entry into the 23 m radius at goal 6, interpolating the radius between polls. Check the 17 s from 17.5 to 0.5 s before entry. Require 8–15 m/s without signals, speed and course consistent with displacement within 1 m/s and 3°, travel 198–204 m within 1 m of integrated speed and a 5–6 m drop. Compute minimum XY separation between all segments including the last training poll. Require >23 m from each training path. Compare at both runs' sample times relative to the window, without shifting the paths. Pilot limits are 2 m, 1 m/s and 2°.
* **Clock.** For a descent check, each lap folder also needs one complete `fold-profiler-*.csv`. `origin_ns` estimates the range for elapsed zero in CLOCK_MONOTONIC. Add each `elapsed_ms` boundary × 1,000,000 to both bounds. Intersect the adjacent Present starts for every drive poll with 1 ms allowance for truncation. Reject an empty intersection or width ≥40 ms. The timer and frame counter are read separately. This estimate cannot identify a displayed frame or establish a meter clock offset.

Use the limits as pilot checks pending real A/A. Retain the full route for district streaming. Keep CPU, display and thermal comparisons separate.

## Did delivery change on the same roads after warm-up?

`lap_display.py` requires the original route test, an exact `lap21` marker, an uninterrupted profiler recording and all 730 display windows. Compare the first and last complete visits to goals 4–6 that start at or after 300 s. Apply the same motion and coverage requirements to these two visits. Keep stops and the other roads in the separate full-session result.

Assign each interval to the window containing its final display, excluding the left endpoint and including the right. Use the actual preceding display even when it falls outside the window. Divide distinct displayed frames by the sum of the 1.7 s windows. The output ranges cover all assignments as the estimated origin crosses display boundaries within its allowed range. They describe clock uncertainty. The reported ready-to-display delay uses the third SurfaceFlinger latency field, which may represent queueing. It cannot establish input latency or identify which work delayed a frame.
