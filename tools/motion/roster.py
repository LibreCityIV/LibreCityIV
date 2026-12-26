"""Read-only comparison of loose IV melee or gait registrations, never clips or archives."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

BOUND = {"meleeanims": "meleeanims.dat", "weaponinfo": "weaponinfo.xml",
         "actiontable": "action_table.csv"}
GAIT_FILES = {"default.dat", "peds.ide", "animgrp.dat"}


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


def gaits(files):
    """Names only. The PC CE model binds animfile, which can differ from animgroup."""
    missing = GAIT_FILES - files.keys()
    if missing:
        raise ValueError(f"missing gait files: {sorted(missing)}")
    defaults = [line.split() for line in lines(files["default.dat"])]
    if (defaults.count(["ide", "common:/data/peds.ide"]) != 1 or
            [row for row in defaults if row[0] == "animgrp"] != [["animgrp", "common:/data/animgrp.dat"]]):
        raise ValueError("review peds.ide or animgrp binding")

    sections = list(lines(files["peds.ide"]))
    if sections.count("peds") != 1:
        raise ValueError("expected one peds section")
    models = {}
    for line in sections[sections.index("peds") + 1:]:
        if line == "end":
            break
        # CE treats a comma as whitespace. Several stock rows omit commas.
        fields = line.replace(",", " ").split()
        if len(fields) != 16 or fields[0] in models:
            raise ValueError("unsupported or duplicate ped row")
        models[fields[0]] = (fields[3], fields[9])
    else:
        raise ValueError("unterminated peds section")
    if not models:
        raise ValueError("empty peds section")

    declared = {}
    for raw in files["animgrp.dat"].decode("latin1").splitlines():
        # The stock file even has a movement line without a closing parenthesis.
        tokens = re.findall(r"[^\s,()]+", raw.partition("#")[0])
        if not tokens or tokens[0].lower() != "movementgroup":
            continue
        if (len(tokens) != 3 or tokens[0] != "MovementGroup"
                or tokens[1] not in ("Resident", "Streaming")):
            raise ValueError("unsupported movement group")
        # CE has an identical repeat. Only compare names and declared residency.
        if declared.setdefault(tokens[2].lower(), tokens[1]) != tokens[1]:
            raise ValueError("conflicting movement group declarations")
    return models, declared


def fallbacks(raw):
    """Direct declarations in moveblend.dat, distinct from CE's earlier melee rules."""
    rules = {}
    for line in lines(raw):
        row = line.split()
        if row[0] != "movement_group":
            continue
        if len(row) != 4 or row[2] != "fallback_group":
            raise ValueError("unsupported moveblend rule")
        if rules.setdefault(row[1], row[3]) != row[3]:
            raise ValueError("conflicting moveblend rules")
    return rules


def stances(files):
    """Keep repetitions. A later model lookup can narrow the list of profiles."""
    if "pedpersonality.dat" not in files:
        return None
    defaults = (s.split() for s in lines(files["default.dat"]))
    binding = [row for row in defaults if row[0] == "pedpersonality"]
    if binding != [["pedpersonality", "common:/data/pedpersonality.dat"]]:
        raise ValueError("review pedpersonality binding")
    result = {}
    for row in people(files["pedpersonality.dat"]):
        result.setdefault(row[0], []).append(row[18])
    return result


def compare_stances(base, candidate, models):
    old, new = stances(base), stances(candidate)
    if new is None:
        return None
    linked = new.keys() & models.keys()
    changes = None if old is None else sorted(k for k in old.keys() | new.keys() if old.get(k) != new.get(k))
    conflicts = {k for k, v in new.items() if len(set(v)) > 1}
    return dict(linked_names=len(linked), unmatched_names=sorted(new.keys() - models.keys()),
                repeated_names=sorted(k for k, v in new.items() if len(v) > 1),
                conflicting_names=sorted(conflicts), changed_names=changes,
                unique_assignments=dict(Counter(new[k][0] for k in linked - conflicts)))


def compare_gaits(base, candidate):
    old, before = gaits(base)
    new, after = gaits(candidate)
    shared = new.keys() & old.keys()
    groups = {key for key in shared if new[key][0] != old[key][0]}
    files = {key for key in shared if new[key][1] != old[key][1]}
    # Built-ins can be available without any declaration in animgrp.dat.
    # Flag names requiring a private lookup. Never claim a clip is missing.
    known = ({name for _, name in old.values()} - before.keys()) | after.keys()
    added = new.keys() - old.keys()
    rules = fallbacks(candidate["moveblend.dat"]) if "moveblend.dat" in candidate else None
    no_rule = changes = None
    if rules is not None:
        no_rule = sorted(k for k in files | added if new[k][1] not in rules)
        if "moveblend.dat" in base:
            previous = fallbacks(base["moveblend.dat"])
            changes = sorted(k for k in previous.keys() | rules.keys() if previous.get(k) != rules.get(k))
    return dict(models=len(new), added_models=sorted(added),
                removed_models=sorted(old.keys() - new.keys()),
                added_groups=sorted(after.keys() - before.keys()), removed_groups=sorted(before.keys() - after.keys()),
                residency_changes=sorted(k for k in after.keys() & before.keys() if after[k] != before[k]),
                animfile_changes=len(files), animgroup_changes=len(groups),
                only_animfile=sorted(files - groups), only_animgroup=sorted(groups - files),
                without_moveblend_rule=no_rule, moveblend_rule_changes=changes,
                stances=compare_stances(base, candidate, new),
                disagreements={k: dict(animgroup=g, animfile=f) for k, (g, f) in new.items() if g != f},
                check_registration={k: f for k, (_, f) in new.items() if f not in known})


def paths(root, *, gait_files=False):
    result = {}
    wanted = (GAIT_FILES | {"moveblend.dat", "pedpersonality.dat"} if gait_files
              else {*BOUND.values(), "default.dat", "pedpersonality.dat"})
    for path in (root / "common" / "data").iterdir():
        name = path.name.lower()
        if name in wanted:
            if name in result:
                raise ValueError("ambiguous casing")
            result[name] = path
    return result


def loose(root, *, gait_files=False):
    return {name: path.read_bytes() for name, path in paths(root, gait_files=gait_files).items()}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("game", type=Path)
    cli.add_argument("--update", action="append", type=Path, default=[])
    cli.add_argument("--gaits", action="store_true", help="compare model gait fields and registrations only")
    args = cli.parse_args()
    base = loose(args.game, gait_files=args.gaits)
    if not args.gaits:
        weapons(base["weaponinfo.xml"])
    print(json.dumps({"base": compare_gaits(base, base) if args.gaits else inspect(base)}, sort_keys=True))
    for index, folder in enumerate(args.update, 1):
        replacement = loose(folder, gait_files=args.gaits)
        candidate = {**base, **replacement}
        report = dict(update=index, files=sorted(replacement))
        if args.gaits:
            report["comparison"] = compare_gaits(base, candidate)
        else:
            report.update(summary=inspect(candidate), comparison=compare(base, candidate))
        print(json.dumps(report, sort_keys=True))
