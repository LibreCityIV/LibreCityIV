# One IV Lab collision

Use this candidate directly with `apk.py --lab`. Only the base IV Lab files directory accepts these two FoldPark requests. Empty, `rainy` and driving requests retain their usual behaviour. The [air burst](../STATUS.md#lab-action) has device evidence for two repeats. It cannot verify car contact. The [short shot](../STATUS.md#lab-shot-end) ended near the old test lane. The pair now starts 3 m farther west. The obstruction and road suitability remain unknown.

## Core trial

Follow the [device rules](../STATUS.md#device-rules) with the same disposable offline slot, High, gamepad, Clip Capture off, a fresh process per start and the same boot for both A runs. Stage exactly five bytes in the private `fold-park` marker, without a newline. Keep every failure, including hangs, missing results and unverified exits.

1. `still` uses the parked view and two additional empty Sultans. Require a clear lane, settled cars and no launch, pair contact or damage after the cue. A failed setup cannot qualify as a negative control.
2. `crash` requests 11 m/s once per car at 5 game seconds. Keep the same setup and 15 s observation. If successful, repeat `crash` once. Stop on failure or mismatch. Check marker consumption, fresh results, exit and restoration separately.

Run each check on the collected `fold-park.csv` and `fold-park.result` folders.

```sh
python3 -B fold8/checks/lab_impact.py still "$CONTROL"
python3 -B fold8/checks/lab_impact.py crash "$A1"
python3 -B fold8/checks/lab_impact.py crash "$A1" "$A2"
```

A hit requires moving together at ≥7 m/s each immediately before IV reports touch of those two handles at a centre distance of 3–5.6 m. Require ≥6 m/s combined speed loss within 200 game ms of touch and 1 s of launch, then ≥3 s at ≤0.5 m/s each. Reject a second contact after separation. A previous damage source can persist after separation. A missed transient contact remains a failed attempt.

The checker returns monotonic query bounds for approach, contact, response, peak loss and recovery. Each frame number identifies the poll only. Compare the same camera, weather, time and other vehicle counts within two at the cue and across the first second. Require agreement within 100 ms to contact, 0.5 m at contact, 2 m/s combined approach speed, 3 m/s speed loss, 50 health points per car and 500 ms to rest.

With a valid script context, the release hook deletes only the two matching empty cars and checks disappearance. An occupied car is released and the trial fails. Loss of script context or process termination requires recovery of the disposable copy. The visibility query cannot prove absence of occlusion.

Run `python3 -B fold8/checks/lab_impact_test.py` on Mac. The synthetic miss keeps the same launch, approach and braking while withholding contact and damage. It must return `FAIL impact-missing`. Optional `--chunks "$LIFT/chunks"` checks local CE registrations and runs the contact and last-damage queries against synthetic objects. Physics and visibility still need a device check.
