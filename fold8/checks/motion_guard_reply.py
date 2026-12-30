"""Private CE input probe for an attack sampled as the player lets go of guard."""
import argparse
import math
from pathlib import Path
import re
import struct
import sys

import ce_jit
from fragment_survey import model_id
from motion_ce import A, BASE, E, clock, sample
from motion_dodge import C, DATA, action, floats, reference, words

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/motion"))
import guard
import roster


def rows(raw):
    return {f[0]: f for line in raw.decode("latin1").splitlines()
            if len(f := line.split(",")) in (42, 43)}


def request(rule, ages, press, release, *, hold=False, rearm=False):
    """Only the two input terms vary in an otherwise admissible CE action.

    press and release count samples back from now. -1 means still guarding.
    The recoil window, stance and target selection are outside this call.
    """
    case = action(rule[0], custom=True)
    mem, pad = case["mem"], case["args"][-2]
    command = {"attack": 1, "attack2": 2}[rule[16]]
    if rule[14:16] != ["and", "1"] or rule[17] != "pressed":
        raise ValueError("unexpected strike input")
    if rule[20] == "1" and rule[21:23] != ["block", "heldUp"]:
        raise ValueError("unexpected guard input")
    # CE parser modes for pressed and heldUp. Exercise the original AND
    # and both native ring scans with the same timestamps across controls.
    mem[C + 0x44] = (words(1, 1, command, 5) + floats(0, 0, float(rule[19]))
                     + words(int(rule[20]), 6, 2) + floats(0, 0, float(rule[24])))
    for binding, ring in ((58 + command, DATA + 0x30000), (63, DATA + 0x31000)):
        samples = []
        for i, age in enumerate(ages):
            if binding == 63:
                down = i > release or (rearm and i == 0)
            else:
                down = i == press or (hold and i < press)
            samples.append(255 * int(down))
            mem[ring + 8 * (-i % 64)] = words(samples[-1], 10000 - age)
        mem[pad + 0x2698 + binding * 16 + 4] = bytes([0, 0, *samples[:2]]) + words(0, ring)
    return case


def accepts(image, rule, step, press, release, *, hold=False, rearm=False, jitter=0):
    ages = [step * i + (jitter if i else 0) for i in range(64)]
    case = request(rule, ages, press, release, hold=hold, rearm=rearm)
    out = reference(case, image)
    if 0x13D9C00 not in out["path"]:
        raise ValueError("press history not consulted")
    return bool(out["eax"] & 255)


def check_mac_tables(files):
    """Keep the Mac host's exact resolver checks in step with the private generator."""
    host = Path(__file__).resolve().parents[2] / "host_pc/visual/main.cpp"
    pins = re.findall(r'\{"([\w-]+)",\s*(\d+), (0x[0-9a-f]+)ull\}', host.read_text())
    profiles = {"stock": files[guard.TABLE], **{k: guard.generate(files, k) for k in guard.TABLES}}
    # A standalone trial can be staged before its host lands. If present,
    # verify it against the same exact byte count and hash as every pin.
    for name in guard.PRIVATE.keys() & {p[0] for p in pins}:
        profiles[name] = guard.generate(files, name)
    if sorted(p[0] for p in pins) != sorted(profiles):
        raise ValueError("unexpected set of Mac melee tables")
    for name, length, expected in pins:
        raw = profiles[name]
        h = 14695981039346656037
        for byte in raw:
            h = ((h ^ byte) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
        if (len(raw), h) != (int(length), int(expected, 16)):
            raise ValueError(f"{name} would not load on Mac Visual")
    old, new = (rows(profiles[k]) for k in ("full-control", "full"))
    if old.keys() != new.keys() or {k for k in old if old[k] != new[k]} != {"MotionReplyR", "MotionReplyL"}:
        raise ValueError("unrelated change in full table")
    for side in ("MotionReplyR", "MotionReplyL"):
        expected = old[side].copy()
        expected[24] = "0.197"
        if float(old[side][24]) != .200 or expected != new[side]:
            raise ValueError("expected only the guard release threshold to change")


def check_slip_hook(files):
    """Keep long and armed dodges on IV's shared counter, including both KOs."""
    full = rows(guard.generate(files, "full"))
    previous = full
    for profile, side, command in (("contact", "Left", "MotionSlipHook"),
                                   ("contact-both", "Right", "MotionSlipHookR")):
        trial = rows(guard.generate(files, profile))
        arm = side[0]
        dodge = full[f"Dodge_{arm}_Res"].copy()
        strike = full[f"Counter_{side}_Act"].copy()
        dodge[34] = strike[0] = command
        strike[39] = f"hook_{arm}_Res"
        if command in previous or trial != {**previous, dodge[0]: dodge, command: strike}:
            raise ValueError(f"{profile} changed more than the ordinary {side} response")
        hook = trial[strike[39]]
        if (hook[27:31:2] != [f"{arm}_HAND", f"{arm}_FOREARM"] or hook[24] != "0"
                or trial[hook[34]][8] != "1"
                or trial[f"Hit_counter_{side}_Act"][28].lower() == hook[0].lower()
                or trial[f"Hit_Hook_{arm}_Front_Act"][28].lower() != hook[0].lower()):
            raise ValueError("expected contact recoil without the paired damage response")
        previous = trial
    for original, option in (("contact", "contact-y"), ("contact-both", "contact-both-y")):
        control, trial = (rows(guard.generate(files, k)) for k in (original, option))
        dodge = control["Dodge_L_Res"].copy()
        strike = control["Counter_Left_KO_B_Act"].copy()
        dodge[38] = strike[0] = "MotionSlipHookY"
        strike[39] = "hook_L_Res"
        if strike[0] in control or trial != {**control, dodge[0]: dodge, strike[0]: strike}:
            raise ValueError("changed more than Y after an ordinary left dodge")
    people = roster.people(files["pedpersonality.dat"])
    player, = (r for r in people if r[0] == "player")
    groups = list(player)
    a, b = (groups.index(k, 11, 18) for k in ("unarmed_player", "counters_player"))
    groups[a], groups[b] = groups[b], groups[a]
    changed = {**files, "pedpersonality.dat": ",".join(groups).encode("latin1")}
    if rows(guard.generate(changed, "full")) != full:
        raise ValueError("unrelated change in full")
    for profile in guard.SLIP_HOOK:
        try:
            guard.generate(changed, profile)
        except ValueError as exc:
            if str(exc) != "expected player hooks before counters":
                raise
        else:
            raise ValueError("accepted a possible KO fallback with unavailable hooks")


def check_cover(image, files):
    """Replay the opponent time check only, with the original task and clock reader."""
    before, after = (rows(guard.generate(files, k)) for k in ("contact", "early-cover"))
    expected = before.copy()
    for name, end, samples in (("MotionGuardJab", 110, (99, 231, 264)),
                               ("MotionGuardCross", 200, (33, 66, 99, 198, 330))):
        expected[name] = before[name].copy()
        expected[name][30] = f"0.0 : {end/1000:.2f}"
        for rule, limit in ((before[name], 400), (after[name], end)):
            lo, hi = map(float, rule[30].split(":"))
            attack = model_id(rule[28])
            for ms in (*samples, limit-1, limit):
                case = clock(ms/1000, .033, override=0)
                case["mem"][E+0x1C] = words(attack)
                case["mem"][C] = words(0, attack, int(rule[29])) + floats(lo, hi) + words(1, 0)
                if bool(reference(case, image)["eax"] & 255) != (ms < limit):
                    raise ValueError(f"{name} unexpected cover window at {ms} ms")
    if after != expected or guard.options("early-cover") != guard.options("contact"):
        raise ValueError("unexpected changes outside opponent straight timing")


def check_hook_blend(image, files):
    """Keep other directions, guard, damage and the opposite hook length intact."""
    before, after = (rows(guard.generate(files, k)) for k in ("contact", "hook-blend"))
    hit = before["Hit_Hook_L_Front_Act"].copy()
    reaction = before["Hit_Hook_L_Res"].copy()
    hit[39] = reaction[0] = "MotionHookHit_Res"
    reaction[9] = "16"
    if (after != {**before, hit[0]: hit, reaction[0]: reaction} or
            model_id(reaction[0]) in {model_id(k) for k in before}):
        raise ValueError("unexpected hook reaction or name collision")

    # K2: interrupted Tough_cross_R. The long receiver is exclusive to
    # the front hit. Keep the two original names for live comparison.
    long_hit = before["Hit_Hook_L_long_Res"].copy()
    uses = [r for r in before.values() if r[39].lower() == long_hit[0].lower()]
    if (len(uses) != 1 or uses[0][28] != "hook_L_long_Res" or
            model_id(uses[0][0]) != 0xDAA91886 or model_id(long_hit[0]) != 0x6FFDB8A9 or
            long_hit[9] != "1000"):
        raise ValueError("unexpected long hook binding")
    long_hit[9] = "16"
    if rows(guard.generate(files, "long-hook")) != {**before, long_hit[0]: long_hit}:
        raise ValueError("changed more than the long left hook blend")

    # CE clip player with blend enabled, zero starting weight, target one.
    # Supply the table rate directly. No animation resource or pose solver.
    for rate in {float(r[9]) for r in (before["Hit_Hook_L_Res"], reaction,
                                      before[long_hit[0]], long_hit)}:
        for hz in (20, 30, 60):
            state = words(0x200001) + floats(0, 0, 0, 0, 0, 1, rate)
            for tick in range(1, 5):
                mem = {A: words(0x185B7CC), A+0x2C: floats(-1), A+0x44: state,
                       BASE+0xD735BC: floats(1/hz)}
                case = sample(0x862EE0, "hook blend", A, [], mem, [(A+0x44, len(state))])
                state, = reference(case, image)["out"]
                weight, = struct.unpack_from("<f", state, 20)
                if not math.isclose(weight, min(1., tick*rate/hz), abs_tol=1e-6):
                    raise ValueError(f"{hz} Hz, step {tick}, unexpected weight {weight}")


def check(game):
    image = ce_jit.read_image(game / "GTAIV.exe")
    files = roster.loose(game)
    check_mac_tables(files)
    check_slip_hook(files)
    check_cover(image, files)
    check_hook_blend(image, files)
    stock, reply = rows(files[guard.TABLE]), rows(guard.generate(files, "reply"))
    both, full = (rows(guard.generate(files, mode)) for mode in ("both", "full"))
    for side in ("Left", "Right"):
        name = f"DAM_Block_{side}_Res"
        if stock[name][36:40:2] != ["None", "None"] or reply[name][36:40:2] != ["MotionReplyR", "MotionReplyL"]:
            raise ValueError("unexpected block continuations")
    for side in "RL":
        hook, move = stock[f"hook_{side}_Act"], reply["MotionReply" + side]
        if move[14:20] != hook[14:20] or move[20:25] != stock["Block_High_Outro_p_Act"][15:20]:
            raise ValueError("expected stock hook and guard release terms")
        for step in (8, 16, 33, 50, 66):
            # Last readable edge and first expired edge at this sample rate.
            last = 200 // step - 1
            for age in (0, last, last + 1):
                for hold in (False, True):
                    if accepts(image, hook, step, age, age, hold=hold) != (age <= last):
                        raise ValueError("unexpected stock hook input")
                    if accepts(image, move, step, age, age, hold=hold):
                        raise ValueError("simultaneous release and press unexpectedly passed")
            if (not accepts(image, move, step, last, last + 1)
                    or accepts(image, move, step, last, -1)
                    or accepts(image, move, step, last, last + 1, rearm=True)):
                raise ValueError("expected an earlier release, never a held guard")
        changed = full[move[0]]
        if both[move[0]] != move or changed != move[:24] + ["0.197"] + move[25:]:
            raise ValueError("unexpected reply change")
        for delta in range(-1, 4):
            if accepts(image, changed, 33, 5, 5, jitter=delta) != (0 <= delta <= 2):
                raise ValueError("expected only 198, 199 and 200 ms, measured from the preceding sample")
        for step in (4, 7, 8, 11, 16, 17, 25, 30, 32, 33, 34, 40, 50, 59, 66):
            last = 200 // step - 1
            same = (last + 1) * step > 197
            for hold in (False, True):
                if accepts(image, changed, step, last, last, hold=hold) != same:
                    raise ValueError(f"{side}/{step}: unexpected same-sample response")
            if not accepts(image, changed, step, last, last + 1):
                raise ValueError("lost an existing response")
            if (accepts(image, changed, step, last, last - 1)
                    or accepts(image, changed, step, last, -1)
                    or accepts(image, changed, step, last, last + 1, rearm=True)
                    or accepts(image, changed, step, last + 1, last + 2)):
                raise ValueError(f"{side}/{step}: stale strike or held guard")
    print("B/Y same-sample input: reply rejects both, full admits 198–200 ms preceding samples.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True)
    check(parser.parse_args().game)
