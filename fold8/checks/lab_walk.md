# Lab3 apartment exit under P1

Tested transfer base **0171f52**. The first passive witness is in 7e73dca.
For a clean local comparison, extract the combined delta below with REV set
to the tested Scenarios commit. Use only a separate Lab3 integration checkout.
The Mac kit and the traffic analysis are unnecessary on the target.

```sh
git diff 7952542 "$REV" -- runtime/input runtime/win32 \
  fold8/checks/lab_story.c fold8/checks/lab_story_test.py fold8/checks/lab_walk.h
```

Append `-DGTA4_LAB_WALK=1` to **C compiler flags** for this CE diagnostic.
The default build has no active walk marker. Preserve Lab3's existing package
check, both guards and the normal shutdown path. No new native registration,
controller remap or script action is needed. The input producer runs inside
the Lab process. The ordinary `foot2` observer remains passive.

On a prepared Mac, run `python3 -B fold8/checks/lab_story_test.py` to check
both configurations. Optionally point `GTA4_TEST_FOOT_REPLAY` at a private
MacFoot active fold-drive.csv. The additional test feeds poses and camera
angles through the actual C pilot and checks each resulting guest XInput
sample within four axis units. The host world and its 2/0 stats are synthetic.
The replay proves agreement of steering and delivery, not a second cold load.

## Controlled comparison for Core

Use a fresh cold process and a separate verified copy of the same single
r4save08 slot for each run. Keep physical P1 absent. After normal loading at
home with control available, issue one exact five-byte fold-drive request.
Start each take with no leftover output. Preserve evidence before cleanup.

* `idle2` connects the temporary P1 in neutral. Expect `FAIL foot-timeout`
  near 45 seconds. Require a full trace at home with zero stick and repeated
  neutral CE reads. A timeout by itself is inconclusive.
* `walk2` follows the nine points using only the left stick and current
  gameplay yaw. Require `OK Roman2 walk 253=2 254=0 N`. The passive witness
  must observe a neutral apartment start, outdoor movement under P1, descent
  and a stable neutral stop on the pavement. An early approach to the goal
  cannot substitute for completing the route.

Collect fold-drive.csv, fold-p1.csv and fold-drive.result. Require matching
row counts and (ms, frame) pairs. The first row precedes attachment and has
zero reads. Every subsequent P1 row reports the preceding command's actual
packet, effective LX/LY and at least one successful guest XInput write.
Compare against the previous raw_x and raw_y scaled by 32767 with Y reversed.
The last goal must be 9 with zero stick and a full second of stable rest.
Check unchanged slot inventory and hashes separately, including the protected
source. A walk is evidence of movement after loading, never new progress.

An occupied slot fails with walk-busy. A replacement revokes the overlay
without clearing the new owner's axes. No guest receipt gives walk-unread.
A sample 220 ms old is expired even between SDL read and delivery. A slow
frame, missed receipt or missing P1 discovery is an input failure and says
nothing about the door. F10, focus loss and shutdown revoke the overlay.
Keep unsuccessful runs. Roll back by removing the opt-in flag and restoring
the base diagnostic build. No change to a save or profile is required.
