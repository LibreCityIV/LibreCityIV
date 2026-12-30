"""Build private CE melee tables from the owner's loose files. Never edit an installation."""
import argparse
from hashlib import sha256
from pathlib import Path

import roster

TABLE = "action_table.csv"
BASE = "95371069174da92fd60b1142e0a9e68ab1a66c30b53830d09d035666fa6141ad"
GROUPS = "56b144b4f9a4122c2bed0597c5c86debc676ef97cfd78caad73c153b52896209"
TABLES = {
    "guard": "e7548653a1e49dea486d7b6ed3f20593d56893ef6db8e7068416f12e0a5bbeef",
    "reply": "ea48245bf6ab121063b4b3256ad0437dca2ee7c6a5f03c127458e493dbf5a421",
    "both": "abec8f4404f27dbee39f57f9116e1fedb818deea9b705f5db2470794bb0c2ca2",
    "feint": "c57f6125763e9e724c6b219343065a7c1dbaf43ffe2c6aad5c60139bb31d7016",
    "full-control": "59d21dff86a17067dadbdbb0104c8a0674788c98a8e240f8847140d573601e29",
    "full": "ccb28b9a61d6274deebd68e3c509146189e60058b7fc7bdfed18d5285899e752",
}
# Standalone trials. Promote to TABLES with the matching Mac resolver pin
# and live action count. Never send new bytes under the existing full pin.
PRIVATE = {
    "contact": "748963b676abf3552c5d32fb0466aa89fa7c99ca7ae2c2dacab6fd60a7e1652d",
    "contact-both": "fb02a757c9a0c16a891445b96cbb2e7cb84bfe44f8293bfed569af9ade539523",
    "contact-y": "b09b0acb27290d8d6292e456889930541f1f3b624a96809177dd06b0ca19d8b1",
    "contact-both-y": "773c6aeb111b5165fe5c3b46a6b77eb77fdc35ff797a4acbc803d4a9a92ebe31",
    "early-cover": "3e692e356e6f2f84fed1df41cea68619324c6324120a35193ef03b9689de8395",
    "hook-blend": "c55ba911c519f25b4d8e8f7f1cc4c7d72f0b33faeb4e9e4c0053253aad69d9e4",
    "long-hook": "893cbb09fb4607c12631e80a642c4e04f8004758d7cbdd16b2a39d03933cd92e",
}
RIGHT_HOOK = ("contact-both", "contact-both-y")
LATE_LEFT = ("contact-y", "contact-both-y")
SLIP_HOOK = ("contact", *RIGHT_HOOK, "contact-y", "early-cover", "hook-blend", "long-hook")
# These are names of existing decisions. Borrow the opponent move, time
# window and relative height. The defender never receives the player's inputs.
MOVES = (("HookL", "Hook_L_Long", "1.0 : 1.4"), ("HookR", "Hook_R_Long", "1.0 : 1.4"),
         ("Jab", "Jab", "1.1 : 1.6"), ("Cross", "Cross_R", "1.1 : 1.6"))


def encode(rule):
    return (",".join(rule) + "\r\n").encode("ascii")


def high_guard(fields, *, early=False):
    check = fields("Test_is_opponent_ai_Act")
    # Only referenced through opponent tests. Never offer this as a player move.
    check[0], check[3], check[4] = "MotionCheckPlayer", "MotionFilter", "player"
    added = []
    block = fields("Tough_Block_High_Intro_Act")
    # Enter the same clip at IV's held-guard position. Preserve the AI's
    # blend, finite playback and exit, without affecting guards vs kicks.
    cover = fields(block[39])
    cover[0] = "MotionCover_Res"
    cover[5] = fields("Block_High_Loop_Res")[5]
    kick = fields("Tough_Block_Kick_Act")
    # Give a viable block the weight of one jab. Retain the stock priority,
    # so a higher priority response still wins and a block is never forced.
    weight = fields("Tough_Jab_Act")[2]
    for suffix, move, reach in MOVES:
        timing = fields(f"Dodge_{move}_Act")
        rule = block.copy()
        rule[0] = "MotionGuard" + suffix
        rule[2] = weight
        rule[5], rule[9] = "1", "1.0 : 500.0"  # available from idle, exclude zero health
        rule[28:31] = timing[28:31]
        # A late decision can give the block only one tick of its
        # four-tick blend before contact. Keep the two long hooks intact.
        if early and suffix in ("Jab", "Cross"):
            rule[30] = "0.0 : 0.11" if suffix == "Jab" else "0.0 : 0.20"
        rule[31], rule[34], rule[35] = kick[31], reach, timing[35]
        # Both tests go through IV's selector. Requiring a viable jab stops
        # the block from winning by default when the punch group isn't loaded.
        rule[36], rule[38] = check[0], "Tough_Jab_Act"
        rule[39] = cover[0]
        added.append(rule)
    return check, added, cover


def bare_opponent(fields):
    # Many bladed attacks share the block hit.
    check = fields("Test_is_opponent_ai_Act")
    check[0], check[3], check[9], check[13] = "MotionBareOpponent", "MotionFilter", "1.0 : 500.0", "unarmed"
    return check


def replies(fields, rows, check, *, simultaneous=False):
    # Reuse the two follow-ups to an ordinary straight.
    released = fields("Block_High_Outro_p_Act")
    locked = fields("LockOn_Jab_Act")
    standing = fields("Tough_Block_Kick_Act")[31]
    rules = []
    for side in ("R", "L"):
        rule = fields(f"hook_{side}_Act")
        rule[0], rule[4], rule[7], rule[9] = "MotionReply" + side, "player", "1", "1.0 : 500.0"
        rule[20:25] = released[15:20]
        # A press needs the preceding sample inside 200 ms. HeldUp needs
        # the last down sample outside its interval. On a shared edge at
        # 33 ms per tick both point to the same sample, six ticks (198 ms)
        # back. Only the combined trial admits that edge.
        if simultaneous:
            rule[24] = "0.197"
        rule[25:27] = locked[25:27]
        rule[31], rule[35], rule[36] = standing, "-0.30 : 0.30", check[0]
        rules.append(rule)
    for side in ("Left", "Right"):
        result = fields(f"DAM_Block_{side}_Res")
        i = rows.index(encode(result))
        if result[36] != "None" or result[38] != "None":
            raise ValueError("occupied block continuation")
        # Last quarter of the recoil, before IV's held-block continuation.
        result[36:40] = [rules[0][0], "0.297 : 0.396", rules[1][0], "0.297 : 0.396"]
        rows[i] = encode(result)
    return rules


def feint(fields, rows, check):
    # A fresh press can turn a committed straight into IV's normal guard.
    # Leave the higher-priority recoil in slot 0 if a contact came first.
    rule = fields("Block_High_Intro_p_Act")
    rule[0], rule[5], rule[9], rule[19] = "MotionFeint", "0", "1.0 : 500.0", "0.067"
    rule[25:27] = fields("LockOn_Jab_Act")[25:27]
    rule[31], rule[32] = fields("Tough_Block_Kick_Act")[31], "1"
    rule[35], rule[36] = "-0.30 : 0.30", check[0]
    for move, window in (("Jab_Res", "0.134 : 0.155"), ("cross_R_Res", "0.134 : 0.220")):
        result = fields(move)
        i = rows.index(encode(result))
        if result[36] != "None":
            raise ValueError("occupied straight continuation")
        result[36:38] = [rule[0], window]
        rows[i] = encode(result)
    return rule


def options(profile):
    if profile != "stock" and profile not in TABLES and profile not in PRIVATE:
        raise ValueError("unknown melee profile")
    if profile == "full-control" or profile in SLIP_HOOK:
        profile = "full"
    return (profile in ("guard", "both", "full"), profile in ("reply", "both", "full"),
            profile in ("feint", "full"))


def insert(raw, profile="guard"):
    if profile not in TABLES and profile not in PRIVATE:
        raise ValueError("unknown melee profile")
    guard, reply, cancel = options(profile)
    rows = raw.splitlines(keepends=True)
    first = next(i for i, line in enumerate(rows) if line.count(b",") == 41 and not line.startswith(b"//"))
    at = max(i for i, line in enumerate(rows) if line.startswith(b"// RESULTS:"))

    def fields(name):
        prefix = name.lower().encode() + b","
        matches = [line for line in rows if line.lower().startswith(prefix)]
        columns = 43 if name.endswith("_Res") else 42
        if len(matches) != 1 or matches[0].count(b",") != columns - 1:
            raise ValueError(f"expected a unique {columns}-column {name}")
        return matches[0].rstrip(b"\r\n").decode("ascii").split(",")

    # Name lookup is linear. Front-load predicates and named follow-ups.
    # Idle AI candidates stay after the original tie-breakers.
    early = []
    if reply or cancel:
        check = bare_opponent(fields)
        early.append(check)
        if reply:
            early.extend(replies(fields, rows, check, simultaneous=profile == "full" or profile in SLIP_HOOK))
        if cancel:
            early.append(feint(fields, rows, check))
    if profile in SLIP_HOOK:
        # Clone just the first follow-up of the ordinary dodge. Long and
        # armed dodges share the original command.
        for side in (("Left", "Right") if profile in RIGHT_HOOK else ("Left",)):
            dodge = fields(f"Dodge_{side[0]}_Res")
            i = rows.index(encode(dodge))
            if dodge[34] != f"Counter_{side}_Act":
                raise ValueError(f"unexpected {side} dodge continuation")
            strike = fields(dodge[34])
            strike[0] = dodge[34] = "MotionSlipHook" if side == "Left" else "MotionSlipHookR"
            strike[39] = fields(f"hook_{side[0]}_Act")[39]
            rows[i] = encode(dodge)
            early.append(strike)
        if profile in LATE_LEFT:
            # At lower target health Y can select KO_B instead of the
            # ordinary hook. Preserve its reach, priority and timing, but
            # let IV check a physical hit. Keep B and long dodges intact.
            dodge = fields("Dodge_L_Res")
            i = rows.index(encode(dodge))
            if dodge[38] != "Counter_Left_KO_B_Act":
                raise ValueError("unexpected left KO continuation")
            strike = fields(dodge[38])
            strike[0] = dodge[38] = "MotionSlipHookY"
            strike[39] = fields("hook_L_Act")[39]
            rows[i] = encode(dodge)
            early.append(strike)
    if guard:
        check, actions, cover = high_guard(fields, early=profile == "early-cover")
        early.append(check)
        rows[at:at] = [encode(rule) for rule in actions]
        rows.append(encode(cover))
    if profile == "hook-blend":
        # Seven other attacks share the receiver. Give just the front
        # hit from the short left hook IV's existing stun blend rate.
        hit = fields("Hit_Hook_L_Front_Act")
        i = rows.index(encode(hit))
        reaction = fields(hit[39])
        hit[39] = reaction[0] = "MotionHookHit_Res"
        reaction[9] = fields("Hit_stun_Res")[9]
        rows[i] = encode(hit)
        rows.append(encode(reaction))
    elif profile == "long-hook":
        # Only Hit_Hook_L_Long_Front_Act uses this reaction.
        reaction = fields("Hit_Hook_L_long_Res")
        i = rows.index(encode(reaction))
        reaction[9] = fields("Hit_stun_Res")[9]
        rows[i] = encode(reaction)
    rows[first:first] = [encode(rule) for rule in early]
    return b"".join(rows)


def generate(files, profile="guard"):
    roster.check_bindings(files["default.dat"])
    if sha256(files[TABLE]).hexdigest() != BASE or sha256(files["meleeanims.dat"]).hexdigest() != GROUPS:
        raise ValueError("expected the reviewed base IV CE action table and melee groups")
    if profile in SLIP_HOOK:
        # CE requires each earlier player group to be ready too. If a mod
        # reverses these, a missing hook can let a lower priority KO win.
        if roster.stances(files) is None:
            raise ValueError("expected the player personality for contact")
        groups = [row[11:18] for row in roster.people(files["pedpersonality.dat"]) if row[0] == "player"]
        if (len(groups) != 1 or "unarmed_player" not in groups[0] or "counters_player" not in groups[0]
                or groups[0].index("unarmed_player") > groups[0].index("counters_player")):
            raise ValueError("expected player hooks before counters")
    result = insert(files[TABLE], profile)
    if sha256(result).hexdigest() != (TABLES | PRIVATE)[profile]:
        raise ValueError("unverified melee output")
    return result


def build(game, out, updates=(), profile="guard"):
    roots = [p.resolve(strict=True) for p in (game, *updates)]
    parent = out.parent.resolve(strict=True)
    if not out.name or out.name in (".", "..") or out.is_symlink() or out.exists():
        raise ValueError("use a new private directory")
    if any(parent.is_relative_to(p) for p in roots) or any(
            (p / ".git").exists() for p in (parent, *parent.parents)):
        raise ValueError("keep the overlay outside the inputs and Git")
    files = {}
    for root in roots:
        files.update(roster.loose(root))
    result = generate(files, profile)
    out = parent / out.name
    out.mkdir(mode=0o700)
    path = out / "common" / "data" / TABLE
    path.parent.mkdir(parents=True)
    with path.open("xb") as target:
        target.write(result)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True)
    parser.add_argument("--update", action="append", type=Path, default=[],
                        help="also check a loose overlay for conflicting tables")
    parser.add_argument("--out", type=Path, required=True, help="new directory outside Git and game data")
    parser.add_argument("--profile", choices=TABLES | PRIVATE, default="guard")
    args = parser.parse_args()
    try:
        path = build(args.game, args.out, args.update, args.profile)
    except (OSError, KeyError, ValueError) as error:
        parser.error(str(error))
    print(f"Private {args.profile} overlay {path}  sha256={(TABLES | PRIVATE)[args.profile]}")


if __name__ == "__main__":
    main()
