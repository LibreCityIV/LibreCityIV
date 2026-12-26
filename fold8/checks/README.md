# Checks by question

All commands run from the repository root. Start with `python3 -B tools/check.py` in a fresh clone. These tests run on synthetic inputs or compact measurements. No phone is contacted.

| What do you want to check? | Command |
| --- | --- |
| Display gaps from overlapping SurfaceFlinger samples | `python3 -B fold8/checks/cadence_test.py` |
| Save structure, titles and statistics | `python3 -B fold8/checks/iv_save_test.py` |
| Draw counts and CPU time per block | `python3 -B fold8/checks/batch_perf_test.py` |
| Totals in the published comparison | `python3 -B fold8/evidence/report.py` |
| Rain rendering and footstep ripples | `python3 -B fold8/checks/rain_paths_test.py` and `python3 -B fold8/checks/iv_ripple_draw_test.py` |
| Do the leg lock and unarmed response preserve lengths, contact and timing? | `python3 -B fold8/checks/motion_lab_test.py` (C++17). [Controls and labelled input](../../tools/motion/README.md) |
| Which model gait or stance would a loose update change? | [`roster.py --gaits`](../../tools/motion/README.md#gaits) compares each overlay separately. `motion_lab_test.py` covers partial updates with synthetic data. |
| Do translated CE melee, strafe, turn, shove, camera, event and footstep calls match x86? | Optional [private PC controls](../../tools/motion/README.md#ce-melee) using `motion_ce.py`, a verified local executable and an isolated translation |
| Does a pedestrian step lose its clip at a sector boundary? | Optional [stock and experimental CE comparison](../../tools/motion/README.md#ce-step) with `motion_avoid.py`. |
| Which contact makes it into the damage queue? | Optional [CE limb sweeps and GJK](../../tools/motion/README.md#ce-hit) with a single synthetic target, two moving parts and an optional isolated ARM64 comparison |
| Can a shoulder withdraw from a wall and then make fresh contact? | [Recovery controls](../../tools/motion/README.md#recovery) cover path grouping, initial overlap in CE and fallback on an unknown reply |
| Does the player dodge use the intended edge without changing other actions? | [Motion Lab build pair, synthetic ring and CE action comparison](../../tools/motion/README.md#dodge) |
| When can a gang opponent guard a punch? | [Guard variants, guest path, rollback and pre-contact choices](../../tools/motion/README.md#high-guard). The portable fixtures use invented rows. |
| Does a mod change the guard, defender response, attacker follow-up or counter with identical combat inputs? | Optional [Delirium comparison](../../tools/motion/README.md#reference) with `--responses`. [Controller and reply checks](../../docs/motion-input.ru.md#compare). [CE decision and follow-up checks](../../docs/motion-guard.ru.md) |
| Can IV update a melee reaction in the starting tick without restarting it? | Optional [CE task check](../../tools/motion/README.md#ce-reaction) with synthetic head, neck and target loss |
| Can IV move the joint used to test a counter after placing the feet? | Optional [CE support, edge and height controls](../../tools/motion/README.md#ce-support) on Mac with synthetic planes or two boxes |
| Foot roll, shoulder clearance and a sloped curb | `python3 -B fold8/checks/contact_probes_test.py` (Clang for the two C probes). [Measurements](../../docs/motion-and-atmosphere.ru.md#probes) |
| Can we distinguish a rotated prop from rounding or a missing definition? | `python3 -B fold8/checks/fragment_survey_test.py` (synthetic). [Optional read-only comparison of loose IV maps](../../docs/mods-and-destruction.ru.md#repeat) |
| Does CE release a part but keep the support solid? | Optional [impulse, segment and damage comparison](../../tools/motion/README.md#ce-fragments) in `motion_fragment.py`. [Effect binding survey](../../docs/motion-fragments.ru.md#effects) with pinned Sollumz. | [Melee, two parts and an intact obstruction](../../docs/motion-objects.ru.md#contact).
| CE files and archive validation | `python3 -B fold8/checks/assets_test.py` and `python3 -B fold8/checks/ce_test.py` |
| Can we identify four shadow passes? | `python3 -B fold8/checks/scene_passes_test.py` |
| Is the frame complete and comparable? | `python3 -B fold8/checks/frame_diff_test.py` |
| Can core code stay independent? | `python3 -B tools/audit/boundaries.py --check-core` |
| Full offline suite on macOS with Apple Clang | `python3 -B fold8/checks/verify.py` |
| Extra native probes and sanitizers on macOS | `python3 -B fold8/checks/verify.py --host` |

The larger suite discovers `*_test.py` in this directory. Some checks need optional tools or libraries and may skip. Keep the final test and skip counts with the host version. A simulated failure in the test log is expected for recovery cases. Use the exit code and final summary to judge the suite.

Other scripts in this directory include device automation and experimental research tools. They are outside the quick checks. Review inputs and the [device rules](../STATUS.md) before running them. Never point them at your only copy of a profile.
