# Apartment to pavement on the private Mac stand

This experiment uses the Technical kit's existing CE archive, support library,
game and session locks. Only the owner's six private source files and host
are temporarily replaced. The launcher, profiles, profile pins, common kit,
game and source saves stay unchanged. Use a clean stand with its stock host.
Keep takes, logs and slots private.

Use the Scenarios revision containing this directory. From a different branch,
extract just the tested sources from that local revision into an empty private
directory. This keeps the matching passive witness and leaves the working tree
untouched. Run from the repository root with the project's Python 3.14.

```sh
F="$(dirname "$(git config librecity.research)")/Bench/Technical"
ROLE=scenarios                     # Core uses core on its own stand
D="$F/$ROLE"
REV=team/r4/scenarios              # pin to the handed-off commit
SRC="$(mktemp -d "$D/foot-code.XXXXXXXX")"
git archive "$REV" tools/macos/foot runtime/win32/fold8_story.h \
  fold8/checks/iv_save.py fold8/checks/iv_save_test.py fold8/checks/profiles.py | tar -xf - -C "$SRC"
P="$SRC/tools/macos/foot"
python3 -B "$P/foot_test.py" "$(git config librecity.research)/Roman2-Walk/points.csv"
"$F/lab" "$ROLE" check
python3 -B "$P/stage.py" "$D" && "$F/lab" "$ROLE" build
```

Each invocation below runs a new exclusive process. Stop on any nonzero
command exit. The stock one-mission input is the default. The optional
neutral control must stay at home until the expected `FAIL foot-timeout`.
A timeout in the moving test always fails.

```sh
python3 -B "$P/run.py" "$D" --neutral
python3 -B "$P/run.py" "$D"
```

For the target, only Core supplies a separate authorized copy as a single
regular file `$D/foot2-copy` on its own stand. Set `EXPECTED_SHA256` from the
independently verified r4save08 receipt. Keep the protected source and the
profile's pinned input-slot out of this operation.

```sh
python3 -B "$P/run.py" "$D" --copy "$D/foot2-copy" --sha "${EXPECTED_SHA256:?}"
```

The runner validates the CE slot metadata and both counters before launch.
Only a fresh copy is visible as SGTA411. It checks slot hashes and the slot
inventory again on exit. The regular scene stager would request a road scene
and is deliberately unused. The frontend Enter sequence ends when the player
appears. The observer waits for fade and control, reads pose and camera yaw,
then runs the passive apartment, outside travel and neutral stop tests from
[fold8_story.h](../../../runtime/win32/fold8_story.h). The expected counters
are exactly 1/0 for foot1 or 2/0 for foot2 on every observation.

The external Python pilot receives fresh observations and drives P1 left stick
only. A separate host reader releases it on missing or expired commands
(220 ms). The pilot stops on reaching the last steering radius and gives up
if a leg stalls for nine seconds. No camera commands, actor tasks, shortcuts,
world edits or mission requests are issued. The steering points come from eight
navigation traces. Those traces alone cannot prove player control.

Require exit zero, a new private `foot.json` and, on the target, the exact
`OK MacFoot street 253=2 254=0 N` result. The receipt includes file hashes,
the binary and input pins and a replay of the evidence. The checks reconstruct
commands from the recorded camera and pose, compare the effective stick with
the external sender and match active packets to successful CE XInput reads.
A completed walk establishes player movement after a cold load. It gives no
credit for a new mission, a new autosave, Android controls or frame timing.

Cancel a live take with `"$F/lab" "$ROLE" stop`. After the runner exits, restore
both the binary and the sources, including after a failed experiment.

```sh
"$F/lab" "$ROLE" restore
python3 -B "$P/stage.py" "$D" --restore
"$F/lab" "$ROLE" check
```
