# Motion and physics lab

Before any new solver, tool or experiment, apply the [reuse review](../../docs/immersion-plan.ru.md#reuse)
and check the [decisions on the existing fixtures](../../docs/motion-reuse.ru.md#keep).
Start with native IV behavior, working implementations and one observation
that would distinguish them. Limit new work to the remaining gap.

Isolated experiments on original stand-ins and optional read-only checks of
private files. See [the opt-in Android comparison](#dodge) for the separate
runtime feature. Do not copy game inputs, translated code or recordings into Git.

## Playing the four profiles on a prepared Mac

[play_city.sh](play_city.sh) is the same local menu used for the street reviews.
Run it from the root of a clean checkout or from a matching private copy of
the tools. It calls [duel.py](duel.py) with an empty writable directory for
each visit. It never writes to the original game, saves or mod packs.

* `MACPROFILE` points to the local Mac visual configuration for the isolated
  CE installation and a copied apartment slot.
* `CITY_BINS` contains `iv/mac_visual`, `ff/mac_visual`, `iv-fight/mac_visual`
  and `ff-fight/mac_visual` from the same revision. All use `--duel --city --mods`.
  Both `ff` variants add `--ff512`. Both `-fight` variants add
  `--melee-dodge --counter-fall`. Verify each executable before use.
* `CITY_PACKS` contains the prepared `ce-shaders-both` overlay and, for the
  optional comparisons, the corresponding single-effect `ce-…-both` overlays.
  [city_mods.py](city_mods.py) checks their inputs. Leave the game directory
  free of `update` and `plugins`.
* `CITY_RUNS` is an existing private directory for sessions. Keep all four
  paths outside the checkout. Use `bash tools/motion/play_city.sh`.

Use 1 or 2 to compare the original rules, 3 or 4 for the local changes.
Menu 06 uses IV High textures on all four layers at 960 × 540. Append
`-` to the layer number for the original Mac default, `*` for High with
maximum filtering, or `+` for High at 1280 × 720 with the SDL high DPI
hint disabled for this process. These are native IV options. Hold them
constant when comparing the four layers.

On the wet avenue and at the parked car, the FF layers start with both
the signal fix and two metered frames. Graphics 17 omits only the signal
fix, 18 omits only the two metered frames, and 19 uses FF night mode 1
instead of 3. Other scenes do not use the metering change.

At 4 or 10, the optional rules in Experimental and Remake use `contact-both`
for an ordinary dodge on either side. The **opponent** number can also
carry a suffix. Compare `3-` (`contact`) to `3+` (`contact-y`) on the builder.
Only the latter changes the low-health Y slot following an ordinary left
dodge. A paired B response remains possible. All three profiles retain
the original long dodge. Vanilla and Enhanced use stock rules.

Location 12 uses the existing avenue with normal traffic. One, five and
fifteen minutes are available. No vehicle or pedestrian is assigned to the
player, and no driving task is issued. A car belongs to the game even if
the player gets in. A mission, death, changed player or entering water
ends the visit. The host allows three minutes of extra wall time. Close
the window to end sooner. At 13 an empty Sultan is parked ahead on the
left. Walk up to its right door and enter with Y. Try X for headlights
once seated, RT for gas, LT for brake and Y again after a full stop.
Other locations are short visits on foot.

## Reviewing matched street clips

Use the [local comparison page](view/compare.html) *after* collecting the
first impression. Cues and links select the nearest frame on paused 30 fps
exports. A cue printed as 3.03 s selects frame 91, counting from zero.
Check the presented frame with `requestVideoFrameCallback`. A value of
`video.currentTime` close to the cue can still show the preceding frame.
Keys 1 and 2 keep the same clip time when
switching sides. Align the exported clips to an event first. Derive each
cue from the captured frame times and the trim, since the guest clock and
the delivered video do not start together. Keep the original questionnaire
and anonymous takes unchanged. This page embeds the key even when hidden.

A link ending in `#2/1/4.37` opens the second pair, first clip, paused
at 4.37 seconds of exported time. Invalid cues fall back to the normal
opening clip. A cue never reveals the labels. For a set of galleries with
a shared parent `index.html`, set `library=True` in the deck to link back.

For private exports outside the clone, use the following Python fragment
from the repository root. Replace the sample cues with observed events.
Use adjacent local MP4 files and an optional sibling questionnaire.

```python
import json
from pathlib import Path

clip = dict(seconds=14, points=[[3.4, "Start of turn"], [4.1, "Foot planted"]])
pair = dict(title="Turn", question="When does the foot stop moving?",
            note="The traffic varies between runs.", clips=[
                dict(clip, src="take-a.mp4", label="IV", details="Original movement"),
                dict(clip, src="take-b.mp4", label="Trial", details="Stride enabled")])
deck = dict(edition="Motion", title="Street", intro="Compare two takes.",
            foot="30 fps", open=False, blind="index.html", pairs=[pair])
template = Path("tools/motion/view/compare.html").read_text()
manifest = json.dumps(deck, allow_nan=False).replace("<", r"\u003c")
with (export_dir / "guide.html").open("x") as page:
    page.write(template.replace("__LIBERTY_REVIEW__", manifest))
```

## Rigid sole and leg

From the repository root with Python 3 and a C++17 compiler:

```sh
python3 -B fold8/checks/motion_lab_test.py
python3 -B tools/motion/measure.py
python3 -B tools/motion/measure.py --csv "$PRIVATE_TRIAL"
```

Without a file, the [comparison](measure.py) extends the [rolling sole](../../fold8/checks/foot_roll.py)
with a synthetic leg of two 46 cm segments. Each plant has an independent
heel and ball label. The optional CSV takes **one actor lifetime and one
foot**, one fresh uncorrected visual pose per simulation tick:

```text
frame,t_s,contact,support,ox,oy,oz,qx,qy,qz,qw,tx,ty,tz,hx,hy,hz,hip_x,hip_y,hip_z,knee_x,knee_y,knee_z,ankle_x,ankle_y,ankle_z,eligible
```

The prefix is the [contact analyzer](../../fold8/checks/motion_contact.py) format.
Measure in metres and seconds. Use a unit XYZW quaternion rotating the local
support plane (+Z normal) into world space. Supply a stable support identifier
including its generation. All landmarks are in world space. Supply independent
`heel`, `toe` (ball), `both` or `air` and an eligibility bit. Use zero to
invalidate the lock on a task or ownership change. Do not infer labels from
the speed of the corrected markers. Missing evidence is a reason to omit a
trial. The program writes a measurement to stdout, never a modified clip.

[Plant](plant.hpp) keeps the active pivot across an overlap, tracks yaw when
both points remain planted, and rotates the correction with the support.
On release the offset decays by elapsed simulation time. A support switch,
identity change, invalid frame or gap resets it. Only a **copy** of the
hip–knee–ankle chain and sole is solved. The knee bend plane follows the
original chain. The requested translation is shortened along its own direction
at the reach limit. Singular poses keep their input. The test parameters
(3 cm horizontal displacement, 0.1 rad yaw, 8° change in flexion per input
pose) are provisional. They do not enforce anatomical limits on a game rig.
No pelvis adjustment, terrain inference, joint rotations, collision edits,
root motion, event timing or control changes are applied to IV.

References for the method include [Kovar, Schreiner and Gleicher](https://research.cs.wisc.edu/graphics/Gallery/kovar.vol/Cleanup/),
[analytic two-joint IK](https://www.theorangeduck.com/page/simple-two-joint)
and [foot locking](https://www.theorangeduck.com/page/inverse-kinematics-foot-locking).
The measurements compare the longest drift **inside a single continuous
marker phase**. An injected offset across the entire step is a different quantity.

<a id="recovery"></a>
## Recovery clearance

[Clearance](clearance.c) exercises the optional [CE path check](../../runtime/motion/ce_sweep.c)
with synthetic sphere and plane responses. The portable tests above compare
seven poses against six individual segments under both initial-overlap policies.
Only the moving shoulder should reach the query, always at its original
radius. Keep an existing contact free to withdraw and detect a later return.
The [CE comparison below](#ce-hit) independently checks the query policy.
The [study](../../docs/motion-recovery.ru.md) covers the failed broad phase,
the increase in clear-path calls and the limits of older Fold8 observations.

For the existing macOS CE selector harness, with trusted private inputs,
use a new path outside the checkout:

```sh
python3 -B fold8/checks/getup_demo.py --chunks "$PRIVATE_CHUNKS" --html "$NEW_OUTPUT"
```

The linked test supplies synthetic poses, fit errors, task state and collision
responses. It checks both signs of a 15 mm bend and injects one failed
reply at a time, including after a valid alternative. These assertions run
in addition to the illustrated large-bend case. This does not enable the
option in the game or certify gameplay.

## Unarmed registrations

With a trusted private base game directory and optional extracted update roots,
each containing `common/data`:

```sh
python3 -B tools/motion/roster.py "$IV_ROOT" --update "$UPDATE_A" --update "$UPDATE_B"
```

[The survey](roster.py) tests each directory separately against the base.
It requires the expected loose bindings in `default.dat`, counts complete
name pairs including recoil and counter responses, and compares canonical
weapon XML per type. It compares all 20 fields in each personality row
and reports changes outside the last field separately. Repeated model names
are retained. It rejects reordered model names, ambiguous file casing,
duplicate declarations and unsupported row formats. Results say nothing
about animation archives, scripts, load order, frame timing or damage.
Do not derive combat windows from a nearby file named `melee.dat`. Check the
`MELEEANIMS`, `WEAPONINFO` and `ACTIONTABLE` bindings. A changed action table
is reported even if every animation registration remains identical. This
lightweight check compares the table's bytes. Use the independent reader
below to compare the actual continuations.

<a id="gaits"></a>
### Model gaits and fight stances

```sh
python3 -B tools/motion/roster.py "$IV_ROOT" --gaits --update "$UPDATE_A" --update "$UPDATE_B"
```

Read the bound `peds.ide` and `animgrp.dat`. Compare column D and column J
by model name. The tested CE movement lookup follows J. Inspect
`only_animfile`, `only_animgroup` and `disagreements` even when the totals
match. `check_registration` flags assignments whose group has no
declaration and was never seen as an undeclared name in the base. It can flag
a new use of a built-in group. Confirm it in CE before changing data.

When present, `moveblend.dat` gives the direct file rules for changed J
assignments and added models. A full base group can work without a rule.
Earlier melee rules can take precedence. With a bound `pedpersonality.dat`,
`stances` also reports linked names, missing or repeated names, changed
stance lists and conflicts. The tally counts distinct matched names with
one consistent assignment. Multiple identical rows count once. Missing
optional inputs give `null`. A changed binding or unsupported layout
requires review. This compares declarations, without loading dictionaries
or resolving archives. [What CE actually selected](../../docs/motion-gaits.ru.md).

<a id="dodge"></a>
## Player dodge in Motion Lab

The [optional CE hook](../../runtime/motion/ce_dodge.c) accepts an edge
whose newer sample is still in the existing player dodge window.
The [host test](../../fold8/checks/ce_dodge.c) uses an invented ring.
The [private comparison](../../fold8/checks/motion_dodge.py) exercises
the whole CE action gate. It runs the original x86 decision and, for
known boundary cases, supplies only a successful button result at the
return site. The optional ARM64 pair links the real handler through the
Android linker’s `--wrap` mechanism. This checks 70 pairs including
inactive custom moves, missing target and invalid phase. See the
[scope, trade-offs and limits](../../docs/motion-input.ru.md#lab).

```sh
python3 -B -m unittest discover -s fold8/checks -p motion_lab_test.py
python3 -B fold8/checks/motion_dodge.py --pe "$IV_ROOT/GTAIV.exe" --lift "$PRIVATE_LIFT"
```

Use the [private Android build inputs](../../docs/build.md) and a
separate output directory for the two arms. Both use the same signing
identity in that directory, game DXVK, archive, and isolated
`com.gta4recomp.fold8.motion` package. `--motion-lab` is the control.
The normal APK and Core Lab keep their original IDs. Both controls omit
the hook. The comparison uses a mapped control, with no touch UI changes.

```sh
for variant in --motion-lab --melee-dodge; do
  python3 -B fold8/checks/apk.py --offline --deps "$DEPS" --out "$WORK/motion" \
    --archive "$WORK/arm64/libgta4lifted.a" --turnip "${FOLD8_TURNIP_SO:?}" "$variant" || break
done
```

For the [fall comparison](../../docs/motion-knockdown.ru.md#fall), add
`--counter-fall "$PRIVATE_LIFT"` to either build. Use an ordinary
diagnostic archive without PGO or ThinLTO. The builder checks the lift
against the archive, recompiles one original object for byte equality
and stages the optional object separately. Leave the switch out for IV.
Current builds also verify the constructor and both callers. The optional
transition requires the [player's KO B receiver](../../docs/motion-fall-scope.ru.md)
and one matching copy of the task in free roam. Older builds through
`556e0d1` tested the broader episode condition and could change unrelated
deaths. Do not mix their receipts with the new `paired_fall` builds.

The offline compiler needs the seven verified JARs in `$WORK/motion/kotlin`.
For an empty private output directory, omit `--offline` on the first build
to use the project’s pinned downloads. Building never authorizes deploying.
Follow the [device rules](../../fold8/STATUS.md#device-rules) and use only
copies in the Motion package. Existing device tools target other IDs.

### Mac Visual

The Mac stock build still selects ten wrappers. The optional switch
adds the same eleventh wrapper as Android. Both the archive producer and
the host builder check [the same inventory](../macos/ce_hooks.py).
Use a separate output per variant or let `--lift` update its own
verified units. With `--archive`, the selected option must match the receipt.

```sh
bash tools/macos/build_visual.sh --out "$PRIVATE/mac-a" --deps "$MAC_DEPS" --lift "$PRIVATE_LIFT"
bash tools/macos/build_visual.sh --out "$PRIVATE/mac-b" --deps "$MAC_DEPS" --lift "$PRIVATE_LIFT" --melee-dodge
bash tools/macos/lift_test.sh "$PRIVATE/mac-b/lift/libgta4lifted.a"
```

The existing Mach-O fixtures cover the weather, contact and recovery
paths. They check that those features still link. The dedicated dodge
tests above check the input change.

<a id="duel"></a>
### Live, private Mac melee comparison

[What each observation means](../../docs/motion-live.ru.md). Use the existing
Mac Visual config for the verified CE input, Vulkan, support library and
disposable slot. Supply an empty output name per take, outside Git, the
install and support directories. Keep the system's single-session lock.
No other take may be active. A shared Mac can be busy with Core or another
researcher. Both hosts need the same three Mac-only observation hooks.
Use the same CE lift for both.

```sh
bash tools/macos/build_visual.sh --out "$PRIVATE/observe" --deps "$MAC_DEPS" --lift "$PRIVATE_LIFT" --duel
bash tools/macos/build_visual.sh --out "$PRIVATE/dodge" --deps "$MAC_DEPS" --lift "$PRIVATE_LIFT" --duel --melee-dodge
python3 -B tools/motion/duel.py --config "$PROFILE" --host "$PRIVATE/observe/build/mac_visual" --out "$PRIVATE/close-a"
python3 -B tools/motion/duel.py --config "$PROFILE" --host "$PRIVATE/observe/build/mac_visual" --out "$PRIVATE/close-b" --guard
```

`--input close` waits until the opponent is at most 1.55 m away before
sending each alternating B/Y command. `--input early` uses time alone
after acquiring the target. For `--input counter` compare both hosts with
the same stock table. The diagnostic sends a one-tick A on the observed
start of a tough jab, cross or hook when the player is idle. The same
drill with `--input read` waits 160 ms and cancels the tap on a different
move, loss of lock or player action. Both try a reply only during an
actual side dodge. Use `--input reply` to tap B or Y once after 125 ms
of an observed block reaction. Compare that same schedule on the same
host with and without `--after-block`. Add `--guard` separately to test
the opponent. These input schedules are artificial. The drill never
calls the action selector on behalf of the controller.

For [simultaneous release](../../docs/motion-guard-reply.ru.md), `--input release`
holds A until a block reaction and switches to B after 125 ms of recoil.
`--input release-y` requests Y instead. Both stop after one response command.
Compare `--profile stock`, `--profile full-control` (200 ms) and `--profile full`
(197 ms) on the ordinary `--duel` host. Check `release_sample` for matching
CPad timestamps. A null result has no confirmed transfer. Compare `recoil_exits`,
`duel_clip`, the first fresh contact and the change in the receiver's HP.
An action linked from a recoil can bypass the idle selector entirely.

To keep both table intervals at 200 ms, use the same `full-control` table
on the comparison host and the separate reply host below. The latter uses
the same CE input call as the dodge trial and leaves the first term intact.
It accepts only `reply`, `both` or `full-control`. First run without `--adaptive`
for the interval at the press. Repeat with `--adaptive` for the latest intervals.
`reply_grants` records checks accepted by that hook, separate from moves played.

```sh
bash tools/macos/build_visual.sh --out "$PRIVATE/release" --deps "$MAC_DEPS" --lift "$PRIVATE_LIFT" --duel --melee-reply
python3 -B tools/motion/duel.py --config "$PROFILE" --host "$PRIVATE/release/build/mac_visual" --out "$PRIVATE/same-a" --profile full-control --input release
python3 -B tools/motion/duel.py --config "$PROFILE" --host "$PRIVATE/release/build/mac_visual" --out "$PRIVATE/same-b" --profile full-control --input release --adaptive
```

For the [manual feint](../../docs/motion-feint.ru.md), repeat `--input feint`
once with `--profile stock` and once with `--profile feint` on the same host.
The drill taps A after the observed jab or right straight starts and
the attack button has been released. Check `straight_to_guard_ms` against
clip events, button edges and contacts. It records adjacent task changes,
including any in stock. The idle selector can miss a continuation.
The tracking take keeps its heading while following the fighters' midpoint
through the hit. At zero HP or reported death it holds the last view.
`fall.fixed_camera` compares the logged eye, requested target and FOV
between 1 and 5.5 s using the same samples as the wrist measurement.
A missing or duplicate observation makes this unknown. Even with a
steady view, check the actual frames for occlusion and stale poses.

Build a separate host with `--duel --counter-fall` in place of
`--duel` to test the same condition on Mac. With `--archive` the
receipt must match those switches. Keep the same action table for
both hosts. For the [paired knockout](../../docs/motion-knockdown.ru.md#fall), use
`--input read`. It allows up to 16 s for the second exchange.
After the first reply, `--input read-jab` waits for a jab and
`--input read-right` for a right cross or hook. These two allow
up to 22 s. These are input deadlines. All three modes can observe an
already active KO B receiver for another 7 s to catch the damage
marker. A low positive HP stop still applies. At zero HP or reported death the script
releases controls, schedules no further attacks and watches for 5.5 s
of game time unless the player is at risk or the scene is aborted.
`fall` is null without that transition. It reports the first positive
native samples relative to the transition, in ms. A null flag means
there was no positive sample. `head_rise_mm` measures the largest rise
above a prior low between 1 and 4 s, independent of the get-up task.
It is null for a short observation or missing pose within the window.
`wrist_step` reports the largest distance in millimetres between
consecutive samples of either wrist from 1 to 5.5 s, the side, elapsed
time and interval in ms. Compare similar intervals. A missed pose
invalidates this metric even when the head window is complete.
`fall.paired` requires the same result and clip at creation, copy and dispatch.
A null `admitted` means no matching decision was recorded, as expected
on the control. Admission alone does not establish a ragdoll transition.
Join `duel_floor` with `duel_pose` and `duel_fall` by both `ms` and
`host_frame`. The five Z values and materials are ordered as head, left
forearm, left hand, right forearm and right hand. They measure road height
under bone origins from 2.2 to 4.35 seconds. Missing rays have no substitute.
Match the same receiving move, health change and placement before
comparing outcomes. An active clip alone does not establish a KO.

Keep `duel.json`, `main.log`, `frames.csv`, `source.mkv` and all staged or
generated data private. Qualification checks are intentionally limited.
Correlate the decision with the two live tasks, pose, animation and health
by game time. Missing a decision opportunity says nothing about the
chance of guarding when eligible. Do not rank takes by total damage unless
the input, distance and opponent action also match.

<a id="high-guard"></a>
## Optional high guard, replies and feints

[Guard study and limits](../../docs/motion-high-guard.ru.md). Generate a
private loose override from the owner's PC CE files. The parent of the
new directory must exist. Do not put it inside Git or a game installation.

```sh
python3 -B tools/motion/guard.py --game "$IV_ROOT" --out "$PRIVATE/guard"
python3 -B tools/motion/guard.py --game "$IV_ROOT" --out "$PRIVATE/reply" --profile reply
python3 -B tools/motion/guard.py --game "$IV_ROOT" --out "$PRIVATE/both" --profile both
python3 -B tools/motion/guard.py --game "$IV_ROOT" --out "$PRIVATE/feint" --profile feint
python3 -B tools/motion/guard.py --game "$IV_ROOT" --out "$PRIVATE/full" --profile full
python3 -B tools/motion/reference.py --source "$DELIRIUM" --responses \
  --game "$IV_ROOT" --update "$PRIVATE/guard" --update "$PRIVATE/reply" --update "$PRIVATE/both" \
  --update "$PRIVATE/feint" --update "$PRIVATE/full"
```

An optional `--update "$LOOSE"` on `guard.py` checks the effective
bindings and table inputs with a mod applied. It never merges a different
action table. The output contains game data. Keep it private.
The [optional reference setup](#reference) compares 300 pre-contact
decisions on stock IV. With the high guard, expect four changed gang decisions,
all four changing the guard flag, zero pedestrian changes and no changes
to immediate hit reactions, dodge counters, their recipients or damage.
The [optional post-block response](../../docs/motion-reply.ru.md)
adds 16 short hooks in 900 independent probes, zero forced pairs.
`both` combines the guard and the post-block response. The extra `feint`
branch gives six guard transitions in 1,200 point-in-time probes and no
forced pair. `full` and `full-control` combine all three options.
Only `guard`, `both` and the two combined tables add a 335th result. Pick just one table for the
live game. Installing a second loose file at the same path replaces the
first, so use the generated combined file to compare multiple features.
The check uses an isolated, pinned Delirium build. No Delirium code ships.

On the CE build `update/` alone does not activate this override.
In a separate offline Motion profile, the tested relative path under
the app's files directory is `gta4_writable/common/data/action_table.csv`.
Use a fresh profile with no existing override. Close the app between
variants. The private file must match the generated SHA-256 before use
and before removing just that file for rollback. The two Motion APKs
share storage. Changing APK alone does not withdraw the override.
The host test checks the actual CE path resolver, including fallback.
No installation, transfer or device activity is part of these commands.

<a id="ce-melee"></a>
## Optional original CE predicates on Mac

Use [the existing Unicorn harness with synthetic actors](../../fold8/checks/motion_ce.py).
The script loads the owner's pinned PC executable through `ce_jit.read_image`.
The test arena defines seven synthetic dispatch tables with eight known
virtual methods. No game tables are stored or required in the checkout.
The calls use test data and isolated state.
It runs isolated melee and event predicates in emulation, without starting the game.
Use the project's Python environment with pefile and Unicorn. For the
second command add Capstone, pyelftools, NDK 28 and a trusted translation
generated by this checkout's [lift tool](../../fold8/checks/lift.py).

```sh
python3 -B fold8/checks/motion_ce.py --pe "$IV_ROOT/GTAIV.exe"
python3 -B fold8/checks/motion_ce.py --pe "$IV_ROOT/GTAIV.exe" --lift "$PRIVATE_LIFT"
```

The second run checks the translation record, compiles the selected
units in a temporary directory, then compares results, live stack, general
and SIMD registers, arena and write ranges against x86. Unsupported
dispatches trap. The suite has 75 command, 307 position, 108 angular sector,
120 player selection, 95 timing, 120 button history, 72 event queries, 12 clip ticks,
30 [approach](../../docs/motion-spacing.ru.md#gap), 100 footstep,
27 [shove choices and 18 interruptions](../../docs/motion-bump.ru.md),
128 [strafe cases](../../docs/motion-gaits.ru.md#directions),
108 [turn corrections](../../docs/motion-turns.ru.md#repeat) and
129 [camera cases](../../docs/motion-camera.ru.md). These last
cases cover mode selection, a held stick and the shared field of view
update. The [offline timing comparison](framing.hpp) runs separately in
`action_check.cpp`. It never writes to the game. The [input checks](../../docs/motion-input.ru.md#edge)
exercise the game's 200 ms test and the time it assigns to a press across
the end of the history buffer. A [full clip tick](../../docs/motion-knockdown.ru.md#marker)
replaces a stale event mask, including at a pause or zero weight. The
recipient task and the historical FusionFix options are separate local
experiments outside this command. The
[selector checks](../../docs/motion-recoil.ru.md#timing) compare the first
instance of a resolved clip with the strongest instance on a layer.
The [boundary probes](../../docs/motion-guard.ru.md#repeat)
test overlapping front and side ranges, including the last rounded bit.
Four named handlers identify the first
argument of the original step request. The remaining footstep cases check
combinations of markers, weights and two players. Audio ends at a stock
guard in the synthetic setup. The comparison also checks call counts and
the guest stack for these cases. The controls
do not parse mods, run a physics solver or measure device performance.
The strafe check supplies the movement flags after dictionary discovery.
It compares the request queue, mode, scalar, vector and guest stack
against x86. The turn cases track two previous offsets, the pending
vector and calls to the collider across six samples, including an
independent contact along one axis and a missing collider. These tests
exclude the private model and clip trials.
The [separate study](../../docs/motion-counters.ru.md) also tested the
26 original incoming windows using private local table inputs.

<a id="ce-step"></a>
## Optional CE pedestrian step on Mac

Use the same private prerequisites as [the CE controls](#ce-melee).

```sh
python3 -B fold8/checks/motion_avoid.py --pe "$IV_ROOT/GTAIV.exe"
python3 -B fold8/checks/motion_avoid.py --pe "$IV_ROOT/GTAIV.exe" --lift "$PRIVATE_LIFT"
```

[The test](../../fold8/checks/motion_avoid.py) exercises the actual final
step selector, random draw and child construction. A synthetic thread
block, one task slot and an oriented reference avoid OS and actor setup.
It first reproduces [the empty selection on a sector boundary](../../docs/motion-avoidance.ru.md#sector).
Only sector 4 for a non-dive is folded into sector 0. The expected clip
comes from the neighbouring valid IV run. The whole task slot, next RNG
state and unchanged paths are checked. Dives are a negative control.
The second command compares stock and experimental ARM64 against their
respective x86 results. Only a temporary copy of one translation unit
gets the extra comparison. The script discards both builds. Unexpected
lowering, dispatch or output fails the comparison. Dynamic instruction
counts are for the isolated call in Unicorn. The test stops before clip
playback and has no effect on a normal build.

<a id="ce-hit"></a>
## Optional CE limb contacts and damage queue on Mac

Use the [same private inputs](#ce-melee) and an export made by this
checkout's [CE metadata tool](../../fold8/checks/ce_cfg.py). For a new
directory outside both the game and repository, create the export once.
For a matching existing one just set `GTA4_CE_CFG` to that directory.

```sh
python3 -B fold8/checks/ce_cfg.py "$IV_ROOT/GTAIV.exe" "$PRIVATE_CFG"
export GTA4_CE_CFG="$PRIVATE_CFG"
python3 -B fold8/checks/motion_hit.py --pe "$IV_ROOT/GTAIV.exe"
python3 -B fold8/checks/motion_hit.py --pe "$IV_ROOT/GTAIV.exe" --lift "$PRIVATE_LIFT"
```

[This control](../../fold8/checks/motion_hit.py) starts at the CE collision
task with synthetic clip events, poses, one level candidate, inert audio,
thread storage, an allocator and empty decision groups. It uses CE to
build the sweeps, sort contacts and enqueue damage. Check two limbs, swap
parts, resume the same attack, probe a reversed forearm and saturate the
eight-entry history deliberately. The latter is a counterexample to
assuming one event per target under all conditions. No presentation or
health change is inferred from the number of records.

The same command exercises the original CE world query against a box
and a sphere. Compare a moving sphere, capsule overlap and explicit initial
overlap. The identical widened chord for opposite bends loses information.
The individual inward segment should hit two thirds of the way along.

Also query a [single object with two parts](../../docs/motion-objects.ru.md#contact)
in both directions and with both index orders. Check the first component and
fraction. A moving sphere can select the farther part after starting inside
the other one. A separate start overlap finds the near part. Both queries
must avoid the level iterator. No contact is reordered in the game.

With `--lift`, replay the in-memory GJK and sphere query inputs independently.
Check the buffers against the original calls in context before comparing
the standalone ARM64 translation. Also run the existing support-point and
GJK controls with native vector and tolerance initialisation. All comparisons
are in emulation. The complete damage dispatch runs only on x86.
[Results and limits](../../docs/motion-contacts.ru.md).

<a id="ce-reaction"></a>
## Optional CE melee reaction on Mac

Use the same Python environment and local PC executable as above.

```sh
python3 -B fold8/checks/motion_reaction.py --pe "$IV_ROOT/GTAIV.exe"
```

[Two CE tasks](../../fold8/checks/motion_reaction.py) receive the same
timeline with separate neck and head matrices, one missing skeleton,
a restored pose, then a lost target. The test supplies storage for one
thread and looks at the final arguments delivered to an inert receiver.
The original dispatch, message builders and task state carry through
12 steps. In the flinch case the optional lean is forced to 75 ms.
A name can occur twice in the starting tick. The second delivery updates
the target without another start. No impulse, hit decision or physical
simulation is inferred here. The [separate comparison](../../docs/motion-reactions.ru.md)
with the ARM64 translation and external SDK is outside this short check.

<a id="ce-support"></a>
## Optional original CE support and melee height on Mac

Use the same private PC executable and Python environment as above.

```sh
python3 -B fold8/checks/motion_support.py --pe "$IV_ROOT/GTAIV.exe"
python3 -B fold8/checks/motion_edge.py --pe "$IV_ROOT/GTAIV.exe"
```

[This control](../../fold8/checks/motion_support.py) asks the stock model
to bind synthetic joints and executes the original two-leg update.
A clear horizontal line and one plane under each foot stand in for
the two collision queries inside the emulator. No world is loaded.
The horizontal checks distinguish the surface query from the ankle.
At six support heights the script carries only the native IK state for
18 updates at 60 Hz. It feeds the resulting target joint height into a
separate position query with fresh and cached values. This isolates a
[possible dependence](../../docs/motion-support.ru.md#exchange).
It cannot establish update order during a live fight.
The separate ARM64 research series exercised the single leg function only.

[The edge test](../../fold8/checks/motion_edge.py) uses the same legs
and [the collision harness](../../fold8/checks/motion_hit.py). Only the
static candidate list replaces level traversal. CE constructs two boxes
and performs the lateral and vertical queries. Both candidate orders
must agree for two approaches to the same pose and for two edges 1 mm
apart. Observe the actual normals for each foot before checking the
[spine and reply](../../docs/motion-support.ru.md#edge). This short
regression does not require the player, any mod, Rust, or a full action table.

<a id="ce-fragments"></a>
## Optional original CE part removal and local line tests

Use the [same private inputs](#ce-melee) and the existing CE comparison.

```sh
python3 -B fold8/checks/motion_fragment.py --pe "$IV_ROOT/GTAIV.exe"
python3 -B fold8/checks/motion_fragment.py --pe "$IV_ROOT/GTAIV.exe" --lift "$PRIVATE_LIFT"
```

[The fixture](../../fold8/checks/motion_fragment.py) supplies two spheres,
two bones, a fixed enclosing box, an inert level slot and an empty effect
dictionary. Construct both shapes in CE so the convex margin is present.
Damage starts at the selected child. Reuse the resulting object
state across contacts. Probe both directions with the CE segment routine,
including its own request setup. Check active shape, material, mask, mass,
bone transform and the number of lookups. A removed part can be invisible to
collision even when its effect name is absent. A repeated binding can request
two effects. Neither case starts a renderer. The separate [impulse cases](../../docs/motion-objects.ru.md#power)
enter one step earlier. Test an exact threshold, zero initial health,
depletion, a fragile part and the mass and event changes.
The optional ARM64 pass builds the branch's two native matrix and skeleton
translation units along with the selected lifted code. The only extra guest
writes outside the common guard are the eight explicitly compared random state
bytes. No level, original asset, falling character or device is simulated.
See [how the controls differ from the map survey](../../docs/motion-fragments.ru.md).

<a id="reference"></a>
## Optional upstream data comparison

[The driver](reference.py) builds [the comparison](reference.rs) against
the unmodified [Delirium Physics data crate](https://github.com/PVCPC/delirium-physics/tree/23aea85bc761c11b6d3798725ef42364e31ffeb4/crates/delirium-data).
Use a trusted local checkout at that revision, Rust with Cargo (tested
with 1.101.0) and Git. The external crate is GPL-3.0-only and requires the
owner's supported game for the data run. Keep this experiment outside the
game, its builds and distribution. Cargo builds in a temporary directory.
The optional fetch populates the crate cache without taking any game
arguments. Skip it if the cache is ready.

```sh
python3 -B tools/motion/reference.py --source "$DELIRIUM" --fetch
python3 -B tools/motion/reference.py --source "$DELIRIUM" --test
python3 -B tools/motion/reference.py --source "$DELIRIUM" --game "$IV_ROOT" \
    --update "$UPDATE_A" --update "$UPDATE_B" --responses --wad "$PLAYER_WAD"
```

The last two commands use offline Cargo. The data run requires the pinned
PC CE executable, `common/data/default.dat` and its loose melee and action
files. The game is never started. It never writes to those inputs. Use only
trusted private files. Each optional update is applied to the base alone.
Each optional WAD argument is an independent loose player dictionary.
No IMG reader, script host, asset export or installation is involved.

* The upstream crate parses the files. Our part checks references and
  compares direct follow-up slots by result identity and slot position,
  counts slots with changed direct rules, targets or windows and reports a separate
  counter subset. A retargeted slot takes precedence over a timing change.
  `old_counter_slots_affected` covers only the direct action. The dodge
  report separately checks input actions and their opponent results,
  loss of the stop request, and the bound group, dictionary and animation.
  `changed_counter_homing` counts shared result IDs from the original
  counter group with different approach flags, target, ranges, desired
  horizontal spacing or heading, rates or stop criteria. This includes
  recipients with no follow-ups. A change to the requested vertical
  offset alone is outside this count. The height range still matters.
  For unchanged dodge slot targets, `changed_reply_test` compares both
  immediate condition references and `changed_reply_result` compares
  the resulting movement and its binding. One changed test can affect
  several slots. These counts can overlap. They exclude more distant
  dependencies and script effects. The default comparison is static.
  A valid change is reported, not automatically treated as an error. Reordering
  can change the raw lists even when the direct slots match.
* `--responses` also runs the upstream [reaction selector](reference_hits.rs)
  on two roles, with and without guard. Per combination, compare a target
  0.95 m ahead with post-hit health 200, no hit group, health 124, and four
  side positions at ±0.94 and ±0.96 m. Other inputs are fixed, including
  combat without retreat, admission allowed, no lock or opponent task,
  and a draw of 41. Missing or cyclic additional tests stop this pass.
  Compare shared strike identifiers only. Report additions and losses
  separately. `changed_hit_damage` and `changed_object_multiplier` count
  changes to the two [impact inputs](../../docs/motion-objects.ru.md#person)
  independently. These are counts of results, not measured health changes.
  Non-finite decoded inputs stop the pass. The reader can map malformed
  text to zero before validation. A choice is a rule, a move is a result, and a clip comparison
  covers its registered binding including absence. Flags can differ even
  with the same move. These counts overlap. A changed WAD payload with an
  unchanged registration is outside this check, as are collisions, damage
  calculation, streaming, scripts and actual playback. See [the x86
  controls and limits](../../docs/motion-guard.ru.md#mods).
  For the [attacker](../../docs/motion-recoil.ru.md), `after_miss` and
  `after_contact` count resulting follow-ups at 0.30 s with only the
  just-struck input changed. No target, input test or streaming loss in
  this separate probe. The corresponding change counts include the full
  next result and its registration. An unchanged count can hide different
  timing, and a later combo is outside the check. These synthetic probes
  use a defence factor of 0.6. For the separate x86 comparison with actual
  profile parameters, see [the body regions](../../docs/motion-guard.ru.md#profiles).
* The same flag compares [counter selection](../../docs/motion-input.ru.md#compare)
  at a fixed 0.65 s. The pinned control mapper supplies neutral, block, kick
  and both punches. Five distinct original unarmed dodge results, three input
  ages, three target positions and two health values give 450 paired probes.
  `replies` counts nonempty results, `changed_reply_choices` compares the
  selected actions, `changed_reply_moves` the results and `changed_reply_clips`
  the clip registrations. `lost_replies` and `gained_replies` count changes
  across the no-result boundary. Categories overlap. The original source
  IDs are held fixed, even if a mod changes how they can be reached.
  Check the structural report for new sources and changes to entry rules.
  For each selected counter with a forced reaction, ask the upstream
  selector for the [recipient's action](../../docs/motion-knockdown.ru.md#mods).
  Use the facing unarmed pedestrian, the source result, no clip phase and
  the same initial health. `paired_responses` counts nonempty recipient
  results. `changed_paired_choices`, `changed_paired_moves` and
  `changed_paired_clips` compare rules, results and clip registrations.
  `lost_pairs` and `gained_pairs` count changes across the no-result
  boundary. `changed_paired_damage` compares the decoded `SelfDamage`
  only where **both** recipients have a result. It excludes health and
  profile scaling. A non-finite decoded amount stops comparison.
  No test here reads a real controller, retimes a clip or simulates a task.
* In the six stops, compare each nonzero source mask after frame zero with
  the sequence returned by the library player. `inclusive` is an intentionally
  overlapping query. `held` samples only the final frame. `different` counts
  mismatched clips. `after_interval_read` compares against an independent
  event cursor using the same library to query short intervals without
  advancing the actual player twice. `hz=0` alternates frame durations of
  1/60, 1/60, 1/12, 1/30, 1/60 and 1/20 s. The stress case uses 96 schedules
  per clip and rate, including pauses and 122 ms hitches. No mapping from
  event bits to a foot, impact, input or sound is assumed. The check covers
  one forward pass only. It cannot certify loops, seeks, blends or mission
  control. See [measurements and decisions](../../docs/motion-reuse.ru.md#foot).

## Whole-body fixtures

[The stop](step.hpp) and [the sparring exchange](spar.hpp) use original
two-link limbs at 120 Hz. Both use a shared geometric solve. All timings
are illustrative. The support labels, control release and outcomes are
external to the correction. The fighting poses are authored in metres,
with standing feet and a lifted trailing heel. Body mass transfer is
suggested by coordinated motion. There is no physical simulation of a
human, a gameplay hit test or a model of injury.

The paired fight takes are the baseline and a reaction plus alignment
of the fist with a contact **marker**. For scenes with a contact the
recorder also writes a `reaction` take with the same response and no hand
correction. The tests keep cues and the rest of the pose invariant between
these last two takes. See the [surface comparison](../../docs/motion-reuse.ru.md#surface)
for why closing the marker gap can make contact with clothing worse.

[Response](exchange.hpp) accepts at most one terminal observation per action.
A miss consumes the action silently. A new task, missed simulation tick,
lost target or dynamic takeover cancels it. Only a confirmed hit or block
with plausible geometry can close a gap up to 22 mm. The small correction
decays over 100 ms without chasing the opponent. Moving-marker sweeps
are diagnostics. A skipped **display** image is different from a lost
simulation observation. The [playback test](view/timeline_test.mjs)
walks all crossed events independently of the displayed pose.

For only the numeric checks and the optional timing test, in a scratch directory:

```sh
c++ -O2 -std=c++17 tools/motion/action_check.cpp -o "$TMPDIR/action_check"
"$TMPDIR/action_check"
c++ -O2 -std=c++17 tools/motion/record.cpp -o "$TMPDIR/record"
"$TMPDIR/record" | node tools/motion/view/timeline_test.mjs
```

The Python test uses a fresh temporary directory for all executables.

## Detachable sign

[A fixed plinth and one slab](board.hpp) are a deliberately bounded
planar rigid-body experiment. The same oriented slab is used for
the picture and segment tests. The input is a prescribed external
impulse. There is no coupled driver, out-of-plane motion or fracture mesh.
Rigid, torsion spring and breakable modes accept the same input. A
glancing hit contributes only its normal component. A strong enough
moment releases the slab with its existing velocity plus the linear and
angular impulse. The trial parameters describe this prop alone.

After release the 480 Hz solver uses gravity, oriented box separation,
a floor contact manifold and 12 passes of accumulated normal and friction
impulses. See [Erin Catto on iterative solvers](https://box2d.org/posts/2024/02/solver2d/).
Small impacts have no restitution. Only the first hard ground contact
after release has a sound cue. Rest requires two supporting points that
bracket the center. This matters when the slab bridges the foot and floor.
Collision continues in the resting pose. A removed instance cannot respond.
The [controls](board_check.cpp) include mirrored hits, a recycled object,
a local crossing, a longer ray that can still hit displaced debris, and
an energy and sleep sweep. The stress sweep varies one impact on a fresh
sign. The discrete solver has no guarantee for arbitrary repeated forcing,
large impulses, or other geometry.
