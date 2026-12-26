"""Read-only IV survey of loose fragment metadata, model definitions and placements.

Simulate only same-path replacements of the base gta.dat map list. Never open
IMG archives or infer a live instance, collision, or break event from a name.
"""
import argparse
import ast
from collections import Counter, defaultdict
from hashlib import sha256
import math
from pathlib import Path
import re
import struct


def model_id(name):
    """IV's case-insensitive Jenkins one-at-a-time resource ID."""
    h = 0
    for byte in name.lower().encode("ascii"):
        h = (h + byte) * 1025 & 0xffffffff
        h ^= h >> 6
    h = h * 9 & 0xffffffff
    return (h ^ h >> 11) * 32769 & 0xffffffff


def groups(data, names=None):
    # Count declarations in loose CE text. Check the two scalar fields at
    # their own group depth without interpreting the rest of the physics.
    stack = []
    n = children = 0
    for line in data.splitlines():
        parts = line.split()
        if not parts:
            continue
        token = parts[0]
        if token in ("minDamageForce", "damageHealth"):
            if (not stack or stack[-1] is None or token in stack[-1]
                    or len(parts) != 2 or not math.isfinite(float(parts[1]))):
                raise ValueError("unexpected fragment field")
            stack[-1].add(token)
        if "{" in parts:
            if token == "group" and names is not None:
                if len(parts) != 3 or parts[-1] != "{":
                    raise ValueError("expected named group")
                names.append(parts[1])
            stack.append(set() if token == "group" else None)
            n += token == "group"
            children += token == "child"
        if "}" in parts:
            if not stack:
                raise ValueError("unbalanced fragment")
            fields = stack.pop()
            if fields is not None and len(fields) != 2:
                raise ValueError("missing group field")
    if stack or not data.lstrip().startswith("fragments") or not n or not children:
        raise ValueError("unexpected fragment structure")
    return n, children


def definitions(data, sections=("objs", "anim", "tobj")):
    section = None
    for line in data.lower().splitlines():
        line = line.strip()
        if not line or line.startswith(("#", ";", "//")):
            continue
        if "," not in line:
            section = line
        elif section in sections:
            yield section, tuple(part.strip() for part in line.split(","))


def sollumz_tag(root):
    """Run only the reviewed static method, without importing Blender or the addon."""
    # Sollumz/Sollumz dab54992e392347006cf693dc04a79fd074fe977, GPL-3.0-or-later.
    source = (root / "ydr/properties.py").read_bytes()
    if sha256(source).hexdigest() != "d5e12e3f2ef44e59b5b10d9d92d3039216abee5868294e08737b33bccd730f45":
        raise ValueError("expected the reviewed Sollumz dab5499 ydr/properties.py")
    cls, = (c for c in ast.parse(source).body
            if isinstance(c, ast.ClassDef) and c.name == "BoneProperties")
    method, = (m for m in cls.body if isinstance(m, ast.FunctionDef) and m.name == "calc_tag_hash")
    method.decorator_list = []
    scope = {"__builtins__": dict(str=str, int=int, ord=ord)}
    exec(compile(ast.Module([method], []), "ydr/properties.py", "exec"), scope)
    return scope["calc_tag_hash"]


def effect_row(row):
    if len(row) <= 9 or not row[9].startswith(("brk_", "dst_")):
        return None
    if len(row) != 18:
        raise ValueError("unexpected IV fragment effect columns")
    # Positions can change while a binding stays the same. Keep duplicates.
    return row[0], row[9], int(row[10]), int(row[11])


def effect_catalog(data):
    limits = {"fragmentfx_break": 25, "fragmentfx_destroy": 52}
    loaded, sizes = set(), Counter()
    section = None
    for line in data.lower().splitlines():
        fields = line.split()
        if not fields or fields[0].startswith(("#", ";", "//")):
            continue
        token = fields[0]
        if token.endswith("_start"):
            section = token.removesuffix("_start")
        elif token.endswith("_end"):
            section = None
        elif section in limits:
            sizes[section] += 1
            if sizes[section] <= limits[section]:
                loaded.add((section, token))
    if sizes.keys() != limits.keys():
        raise ValueError("missing IV fragment effect section")
    return loaded, sizes


def binding_status(tags, model, number):
    if model not in tags:
        return "missing_tune"
    if number in (-1, 0):
        return "wildcard" if number == -1 else "zero"
    matches = tags[model][number]
    return "ambiguous" if matches > 1 else "matched" if matches else "unresolved"


def unpack_pose(raw):
    x, y, z, *q = struct.unpack("<7f", raw)
    length = math.hypot(*q)
    if not (math.isfinite(length) and length and all(map(math.isfinite, (x, y, z)))):
        raise ValueError("invalid WPL pose")
    return (x, y, z), [v / length for v in q]


def instances(data):
    # WPL v3, first section only. https://www.grandtheftwiki.com/WPL
    if len(data) < 68:
        raise ValueError("short WPL header")
    version, n = struct.unpack_from("<II", data)
    if version != 3 or n > (len(data) - 68) // 48:
        raise ValueError("unsupported or truncated WPL instances")
    for start in range(68, 68 + 48 * n, 48):
        raw = data[start:start + 28]
        unpack_pose(raw)
        yield struct.unpack_from("<I", data, start + 28)[0], raw


def pose_changes(old, new):
    """Cancel exact multisets first. Pair only mutually unique nearby records."""
    before = [(key, *unpack_pose(raw)) for key, raw in (old - new).elements()]
    after = [(key, *unpack_pose(raw)) for key, raw in (new - old).elements()]
    nearby = [[j for j, (other, pos, _) in enumerate(after)
               if key == other and math.dist(xyz, pos) <= .01] for key, xyz, _ in before]
    degree = Counter(j for matches in nearby for j in matches)
    paired = 0
    turns = []
    for (key, _, q), matches in zip(before, nearby):
        if len(matches) == 1 and degree[matches[0]] == 1:
            paired += 1
            other = after[matches[0]][2]
            dot = abs(sum(a * b for a, b in zip(q, other)))
            angle = math.degrees(2 * math.acos(min(1., dot)))
            if angle > .5:
                turns.append((key, angle))
    return len(before), len(after), paired, turns


def files(root, subdir, extensions):
    result = {}
    for path in (root / subdir).rglob("*"):
        if path.suffix.lower() not in extensions or not path.is_file():
            continue
        key = path.relative_to(root).as_posix().lower()
        if key in result:
            raise ValueError(f"ambiguous file: {key}")
        result[key] = path
    return result


def survey(game, update=None, tag=None):
    base = files(game, "pc/data/maps", {".ide", ".wpl"})
    overrides = files(update, "pc/data/maps", {".ide", ".wpl"}) if update else {}
    tunes = files(game, "common/data/fragments", {".tune"})
    if update:
        replacements = files(update, "common/data/fragments", {".tune"})
        if not overrides and not replacements:
            raise ValueError("expected loose maps or fragment tunes under update")
        tunes.update(replacements)
    if not tunes:
        raise ValueError("no fragment metadata")
    counts, digests, tags = {}, {}, {}
    for key, p in tunes.items():
        name, raw = Path(key).stem, p.read_bytes()
        bones = [] if tag else None
        counts[name] = groups(raw.decode("latin1"), bones)
        if tag:
            tags[name] = Counter(map(tag, bones))
        digests[name] = sha256(raw).digest()
    if len(counts) != len(tunes):
        raise ValueError("ambiguous tuning name")
    catalog = (game / "common/data/gta.dat").read_text("latin1").lower()
    entries = re.findall(r"^[ \t]*(ide|ipl)\s+platform:/(data/maps/\S+)", catalog, re.M)
    rows = defaultdict(Counter)
    effects = Counter()
    sections = ("objs", "anim", "tobj") + (("2dfx",) if tag else ())
    poses = defaultdict(Counter)
    used = Counter()
    replaced = Counter()
    for kind, path in entries:
        key = "pc/" + (path.removesuffix(".ipl") + ".wpl" if kind == "ipl" else path)
        if key not in base:
            raise ValueError(f"missing base map: {key}")
        source = overrides.get(key, base[key])
        used[kind] += 1
        replaced[kind] += key in overrides
        if kind == "ide":
            for section, row in definitions(source.read_text("latin1"), sections):
                if section == "2dfx":
                    if binding := effect_row(row):
                        effects[(key, *binding)] += 1
                else:
                    rows[row[0]][key, section, row] += 1
        else:
            for mid, pose in instances(source.read_bytes()):
                poses[mid][key, pose] += 1
    if not rows or not poses:
        raise ValueError("empty IV map survey")
    names = set(counts) | set(rows)
    ids = {model_id(name): name for name in names}
    if len(ids) != len(names):
        raise ValueError("ambiguous model ID")
    placed = {ids[mid]: ps for mid, ps in poses.items() if mid in ids}
    catalog_fx = None
    if tag:
        path = "common/data/effects"
        indexes = files(game, path, {".dat"})
        if update:
            indexes.update(files(update, path, {".dat"}))
        catalog_fx = effect_catalog(indexes[path + "/entityfx.dat"].read_text("latin1"))
    return dict(counts=counts, rows=rows, placed=placed, digests=digests, tags=tags,
                effects=effects, catalog_fx=catalog_fx,
                ide=used["ide"], wpl=used["ipl"], overlay_ide=replaced["ide"],
                overlay_wpl=replaced["ipl"], instances=sum(p.total() for p in poses.values()))


def report_effects(result, control, selected):
    bindings = result["effects"]
    old = control["effects"]
    names, sizes = result["catalog_fx"]
    missing = Counter()
    statuses = Counter()
    matched = defaultdict(set)
    counts = Counter()
    mismatched_type = 0
    for _, model, effect, kind, number in bindings.elements():
        status = binding_status(result["tags"], model, number)
        statuses[status] += 1
        if status == "matched":
            matched[model].add(number)
            counts[model] += 1
        event = "fragmentfx_break" if effect.startswith("brk_") else "fragmentfx_destroy"
        mismatched_type += kind != (3 if event == "fragmentfx_break" else 4)
        if (event, effect) not in names:
            missing[effect] += 1
    print("fx", dict(sizes), "outside_table", dict(missing), "other_type", mismatched_type)
    print("bindings", bindings.total(), dict(statuses), "models", len(matched),
          "distinct_parts", sum(map(len, matched.values())),
          "removed", (old - bindings).total(), "added", (bindings - old).total())
    for name in sorted(set(selected or ())):
        print("fx_model", name, "matched", counts[name], "distinct_parts", len(matched[name]))


def report(result, control, selected):
    counts, rows, placed = (result[k] for k in ("counts", "rows", "placed"))
    defined = rows.keys() & placed.keys()
    keys = counts.keys() & defined
    print(*(f"{k}={result[k]}" for k in ("ide", "wpl", "overlay_ide", "overlay_wpl", "instances")))
    print(f"defined_instances={sum(placed[k].total() for k in defined)}",
          f"tunes={len(counts)} groups={sum(g for g, _ in counts.values())}",
          f"children={sum(c for _, c in counts.values())}",
          f"multigroup={sum(g > 1 for g, _ in counts.values())}",
          f"defined_tunes={len(counts.keys() & rows.keys())}",
          f"placed_tunes={len(keys)} matched_instances={sum(placed[k].total() for k in keys)}")
    print("model groups children defined placements changed_ide old_only new_only paired turned",
          "changed_tune maps turns_deg")
    for name in sorted(set(selected) if selected else counts):
        g, c = counts[name]
        old = control["placed"].get(name, Counter())
        new = placed.get(name, Counter())
        maps = Counter()
        for (key, _), n in new.items():
            maps[Path(key).stem] += n
        lost, added, paired, turns = pose_changes(old, new)
        print(name, g, c, int(name in rows), new.total(),
              int(rows.get(name) != control["rows"].get(name)),
              lost, added, paired, len(turns),
              int(control["digests"].get(name) != result["digests"][name]),
              ",".join(f"{k}={v}" for k, v in sorted(maps.items())) or "-",
              ",".join(f"{Path(k).stem}={angle:.3f}" for k, angle in sorted(turns)) or "-")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("--update", type=Path, help="directory above pc/data/maps")
    parser.add_argument("--model", action="append", type=str.lower)
    parser.add_argument("--sollumz", type=Path, help="include effect bindings with Sollumz dab5499")
    args = parser.parse_args()
    tag = sollumz_tag(args.sollumz) if args.sollumz else None
    control = survey(args.game, tag=tag)
    result = survey(args.game, args.update, tag) if args.update else control
    for key in args.model or []:
        if key not in result["counts"]:
            parser.error(f"unknown tuning name: {key}")
    report(result, control, args.model)
    if tag:
        report_effects(result, control, args.model)
