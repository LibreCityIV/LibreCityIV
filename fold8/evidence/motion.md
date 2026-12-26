# Motion & Physics · what the original game already does

[Project scope](../../RECOMP-PLAN.md#city) · [Android results](README.md) · [Describe a scene](https://github.com/LibreCityIV/LibreCityIV/issues/new?template=scene.yml)

**26 December 2026 · Mac research, local snapshot `6ca86ff`.** These are selected findings from a separate research branch. The tests used synthetic poses and inputs, isolated calls into a privately supplied PC Complete Edition 1.2.0.59 and, in selected comparisons, emulated ARM64. This checkout contains the summary. It does not include that branch's fixtures, private inputs or experimental runtime changes. No change to combat, controls, recovery or destructible objects has been qualified on Android.

## A foot at the curb

Beside a synthetic 16 cm step, two trials started the ankle 11 mm apart horizontally and brought it to the same position. At **9 of 12 selected positions**, IV kept a different supporting surface for the same final pose depending on its starting position. The effect appeared at 30, 60 and 120 updates per second. The fixture held each final pose for two seconds without simulating a full walking cycle. These deliberately chosen edge cases cannot estimate how often a player sees sliding.

**What to check in motion.** Follow the heel and toe through a whole step in both directions. Record when the support changes and where the planted foot moves relative to that support. A still frame loses the history that distinguishes the two approaches.

## A dodge, a counter and a camera turn

Before extending the counter window, check whether the game saw the button press. In 100 evenly shifted tests of a 16 ms press, a snapshot of controller state missed the press 52 times at 30 polls per second, four at 60 and zero at 120.

![Missed 16 ms presses in orange. 52 of 100 missed at 30 Hz, 4 at 60 Hz and 0 at 120 Hz.](../../site/input.svg)

The event queue retained both edges in these tests. The live input path and polling rate still need to be observed. The [packet consistency fix](../STATUS.md#input-snapshot) addresses a separate race when reading the controller state.

With a half-stick input and release over 200 ms, the original melee camera changed pitch by 2.46° at 30 updates per second and 11.35° at 120. The [FusionFix 5.1.2 zoom adjustment](https://github.com/ThirteenAG/GTAIV.EFLC.FusionFix/blob/cad0970e2c82712d86c849974b62d078331ddd88/source/frameratevigilante.ixx#L938) restored the field of view in this test. Pitch still changed by 12.39° at 120. A separate prototype matched pitch for aligned inputs at six rates, but increased the error on a reversal between samples at 40 Hz from 0.16° to 0.51°.

**What to check in motion.** Follow one press through input sampling, animation update, dodge and counter selection. Check the opponent's position on screen through an abrupt reversal and an obstruction. Keep the existing timing and camera until a change works for both steady and interrupted input.

## How much space does a dodge create?

All 60 selected counters queued a second action for the other fighter. This verifies task selection. The tests stopped before simulating a fall. Across 1,248 paired trials, a dodge cancelled all 568 ordinary tracking requests while preserving all 416 close-range separation requests. IV already makes room for the two bodies even when the attacker stops following a target.

A prototype that limited approach speed using a 30 Hz reference reduced average position error. It also made 80 of 864 synthetic dodges worse. Keep IV’s spacing. Check how far both fighters actually travel before changing reach or timing.

## A fall beside a wall

Combining parts of a shoulder trajectory into a straight line can hide a collision or invent one. Checking the segments individually corrected both kinds of error in a synthetic recovery test. It also raised the number of queries on a clear path from 12 to 40. The research branch changes an optional probe. Stock recovery remains the reference.

**What to check in motion.** Find an actual fall with two legal recovery choices. Verify that the shoulder can leave an existing contact, that a later impact is detected, and that recovery time and player control survive. Measure the extra work even when nothing is hit.

## A panel comes loose

IV's own part-removal path was tested on a prop made of two spheres. In each direction, 45 of 121 rays stopped hitting the removed part, 13 still hit the support and 63 remained clear. A first test had used an incomplete query setup. Both architectures agreed even though the support had disappeared from some results.

A second test used two unequal parts of one object. The original contact order selected the first surface in 224 of 448 trials. Sorting reported points gave 336. IV’s existing swept-sphere query on that object gave 448 when the swing started clear, but missed initial overlaps. That failure matters when a fist starts inside the object. Keep the original hit selection and damage rules.

**What to check in motion.** Start with an existing breakable object. After an impact, check the opening, the remaining support, the detached part and whether a pedestrian can pass through. The synthetic test applied damage directly. It cannot establish that a street collision, sound, effects or navigation work together.

These questions are independent of [campaign milestones](../../RECOMP-PLAN.md#milestones). The current campaign tests keep optional effects off. Future experiments should reuse IV's own events where possible and keep the original behavior available.
