"""Read-only comparison of loose IV melee registrations, never clips or archives."""
import argparse
from collections import Counter
import json
from pathlib import Path
import xml.etree.ElementTree as ET

BOUND = {"meleeanims": "meleeanims.dat", "weaponinfo": "weaponinfo.xml",
         "actiontable": "action_table.csv"}


def lines(raw):
    for line in raw.decode("latin1").splitlines():
        content = line.partition("#")[0].strip().lower()
        if content:
            yield content


def registrations(raw):
    groups = {}
    rows = iter(lines(raw))
    for line in rows:
        if line != "melee_anim_group:":
            raise ValueError("unexpected group delimiter")
        header = next(rows, "").split()
        if len(header) < 3 or header[0] in groups:
            raise ValueError("missing or duplicate animation group")
        clips = {}
        for entry in rows:
            if entry == "end_anim_group":
                break
            name, *flags = entry.split()
            if name in clips or any(not f.startswith("-") for f in flags):
                raise ValueError("unexpected or duplicate animation entry")
            clips[name] = flags
        else:
            raise ValueError("unterminated animation group")
        if not clips:
            raise ValueError("empty animation group")
        groups[header[0]] = header[1:], clips
    return groups


def summary(groups):
    player = groups["unarmed_player"][1]
    counters = groups["counters_player"][1]
    moves = [name for name in player if not name.endswith("_recoil")]
    response = [name for name in counters if name.startswith("counter_")]
    return dict(groups=len(groups), entries=sum(len(g) for _, g in groups.values()),
                moves=len(moves), with_recoil=sum(n+"_recoil" in player for n in moves),
                counters=len(response), with_response=sum("hit_"+n in counters for n in response),
                dodges=sum(n.startswith("dodge_") for n in counters),
                blocks=sum(n.startswith("dam_block_") for n in groups["hits_pool"][1]),
                root_flags=sum("-rotatesroot" in flags
                               for _, g in groups.values() for flags in g.values()))


def weapons(raw):
    result = {}
    for node in ET.fromstring(raw).findall("weapon"):
        kind = node.get("type")
        if not kind or kind in result:
            raise ValueError("missing or duplicate weapon type")
        result[kind] = ET.canonicalize(ET.tostring(node), strip_text=True)
    if "UNARMED" not in result:
        raise ValueError("no UNARMED registration")
    return result


def people(raw):
    result = []
    for line in lines(raw):
        row = tuple(s.strip() for s in line.split(","))
        if len(row) != 20:
            raise ValueError("unexpected pedpersonality layout")
        result.append(row)
    if not result:
        raise ValueError("missing personality registrations")
    return result


def check_bindings(raw):
    defaults = [line.split() for line in lines(raw)]
    for tag, name in BOUND.items():
        if [row[1:] for row in defaults if row[0] == tag] != [["common:/data/" + name]]:
            raise ValueError(f"{tag} has a different binding")


def inspect(files):
    check_bindings(files["default.dat"])
    if not files["action_table.csv"].strip():
        raise ValueError("empty action table")
    groups = registrations(files["meleeanims.dat"])
    peds = people(files["pedpersonality.dat"])
    if any(row[13] not in groups for row in peds):
        raise ValueError("unresolved unarmed group")
    return dict(**summary(groups), rows=len(peds), names=len({r[0] for r in peds}),
                styles=dict(Counter(r[13] for r in peds)),
                pairings=dict(Counter(r[13] + "/" + r[18] for r in peds)),
                watch=sum("watchfight" in r[-1].split("+") for r in peds))


def compare(base, candidate):
    old, new = (weapons(x["weaponinfo.xml"]) for x in (base, candidate))
    a, b = (people(x["pedpersonality.dat"]) for x in (base, candidate))
    if [r[0] for r in a] != [r[0] for r in b]:
        raise ValueError("cannot pair personality rows by position")
    return dict(unarmed_changed=old["UNARMED"] != new["UNARMED"],
                weapon_changes=sum(old.get(k) != new.get(k) for k in old.keys() | new.keys()),
                registration_bytes_changed=base["meleeanims.dat"] != candidate["meleeanims.dat"],
                action_table_bytes_changed=base["action_table.csv"] != candidate["action_table.csv"],
                row_changes=sum(x != y for x, y in zip(a, b)),
                first_19_changes=sum(x[:-1] != y[:-1] for x, y in zip(a, b)),
                taxi_only=sum(x[:-1] == y[:-1] and "+taxidriver"+x[-1] == y[-1]
                              for x, y in zip(a, b)),
                watch_changes=sum(("watchfight" in x[-1].split("+")) !=
                                  ("watchfight" in y[-1].split("+")) for x, y in zip(a, b)))


def paths(root):
    result = {}
    for path in (root / "common" / "data").iterdir():
        name = path.name.lower()
        if name in BOUND.values() or name in {"default.dat", "pedpersonality.dat"}:
            if name in result:
                raise ValueError("ambiguous casing")
            result[name] = path
    return result


def loose(root):
    return {name: path.read_bytes() for name, path in paths(root).items()}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("game", type=Path)
    cli.add_argument("--update", action="append", type=Path, default=[])
    args = cli.parse_args()
    base = loose(args.game)
    weapons(base["weaponinfo.xml"])
    print(json.dumps({"base": inspect(base)}, sort_keys=True))
    for index, folder in enumerate(args.update, 1):
        replacement = loose(folder)
        candidate = {**base, **replacement}
        print(json.dumps(dict(update=index, files=sorted(replacement), summary=inspect(candidate),
                              comparison=compare(base, candidate)), sort_keys=True))
