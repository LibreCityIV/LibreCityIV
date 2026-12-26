"""Build the opt-in CE high guard from the owner's loose files. Never edit an installation."""
import argparse
from hashlib import sha256
from pathlib import Path

import roster

TABLE = "action_table.csv"
BASE = "95371069174da92fd60b1142e0a9e68ab1a66c30b53830d09d035666fa6141ad"
GROUPS = "56b144b4f9a4122c2bed0597c5c86debc676ef97cfd78caad73c153b52896209"
TRIAL = "567f91593ec9229079cf98185d498b368a4f516efdcf9eea5b9f91d52b449515"
# These are names of existing decisions. Borrow the opponent move, time
# window and relative height. The defender never receives the player's inputs.
MOVES = (("HookL", "Hook_L_Long", "1.0 : 1.4"), ("HookR", "Hook_R_Long", "1.0 : 1.4"),
         ("Jab", "Jab", "1.1 : 1.3"), ("Cross", "Cross_R", "1.1 : 1.3"))


def insert(raw):
    rows = raw.splitlines(keepends=True)
    # This format alternates actions and results. Preserve the relative
    # order of all old rules and the indices of every animation result.
    first = next(i for i, line in enumerate(rows) if line.count(b",") == 41 and not line.startswith(b"//"))
    at = max(i for i, line in enumerate(rows) if line.startswith(b"// RESULTS:"))

    def fields(name):
        prefix = name.lower().encode() + b","
        matches = [line for line in rows if line.lower().startswith(prefix)]
        if len(matches) != 1 or matches[0].count(b",") != 41:
            raise ValueError(f"expected a unique 42-column {name}")
        return matches[0].rstrip(b"\r\n").decode("ascii").split(",")

    check = fields("Test_is_opponent_ai_Act")
    # Only referenced through opponent tests. Never offer this as a player move.
    check[0], check[3], check[4] = "MotionCheckPlayer", "MotionFilter", "player"
    added = []
    block = fields("Tough_Block_High_Intro_Act")
    kick = fields("Tough_Block_Kick_Act")
    for suffix, move, reach in MOVES:
        timing = fields(f"Dodge_{move}_Act")
        rule = block.copy()
        rule[0] = "MotionGuard" + suffix
        rule[5], rule[9] = "1", "1.0 : 500.0"  # available from idle, exclude zero health
        rule[28:31] = timing[28:31]
        rule[31], rule[34], rule[35] = kick[31], reach, timing[35]
        # Both tests go through IV's selector. Requiring a viable jab stops
        # the block from winning by default when the punch group isn't loaded.
        rule[36], rule[38] = check[0], "Tough_Jab_Act"
        added.append(rule)
    rows[at:at] = [(",".join(rule) + "\r\n").encode("ascii") for rule in added]
    # CE looks this up linearly by name. Put the predicate first and
    # leave the four selectable additions after the stock tie-breakers.
    rows.insert(first, (",".join(check) + "\r\n").encode("ascii"))
    return b"".join(rows)


def generate(files):
    roster.check_bindings(files["default.dat"])
    if sha256(files[TABLE]).hexdigest() != BASE or sha256(files["meleeanims.dat"]).hexdigest() != GROUPS:
        raise ValueError("expected the reviewed base IV CE action table and melee groups")
    result = insert(files[TABLE])
    if sha256(result).hexdigest() != TRIAL:
        raise ValueError("unverified guard output")
    return result


def build(game, out, updates=()):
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
    result = generate(files)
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
    args = parser.parse_args()
    try:
        path = build(args.game, args.out, args.update)
    except (OSError, KeyError, ValueError) as error:
        parser.error(str(error))
    print(f"Private guard overlay {path}  sha256={TRIAL}")


if __name__ == "__main__":
    main()
