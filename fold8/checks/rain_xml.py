"""Compare checked IV rain emitters and rehearse a one-attribute override in scratch space."""
import argparse
import json
import math
from pathlib import Path
import re
from xml.parsers import expat

from visual_assets import checked_path, digest, export, inventory, rollback_test

# Use the case actually requested by CE, independent of the mod's lower-case name.
ASSET = Path("pc/data/effects/gtaRainEmitter.xml")
# Fold8 stage 1, pc/data/effects. The other emitter in common/data matches FF.
CE_SHA256 = "79aae66f1b9d4241cb921bab849f25658a268727e5fb6f20fec1173659e48df7"
UPDATE = Path("update") / ASSET.as_posix().lower()
DECIMAL = re.compile(r"[+-]?[0-9]+(?:\.[0-9]+)?")


def emitter(data):
    """Expat locates the actual start tag even with comments, BOM and CRLF."""
    parser = expat.ParserCreate("UTF-8")
    stack, spans, fields = [], [], {}

    def start(name, attrs):
        if len(stack) == 1:
            fields.update({f"{name}.{key}": value for key, value in attrs.items()})
        if name == "vel":
            if stack != ["rage__ptxSimpleEmitter"] or "z" not in attrs:
                raise ValueError("Expected emitter/vel.z")
            pos = parser.CurrentByteIndex
            tag = data[pos:data.index(b">", pos)]
            matches = list(re.finditer(rb"""\s+z\s*=\s*(['"])([^'"]*)\1""", tag))
            if len(matches) != 1 or matches[0][2] != attrs["z"].encode():
                raise ValueError("Ambiguous vel.z")
            spans.append((pos + matches[0].start(2), pos + matches[0].end(2)))
        stack.append(name)

    def reject_doctype(*args):
        raise ValueError("Unexpected XML doctype")

    parser.StartDoctypeDeclHandler = reject_doctype
    parser.StartElementHandler = start
    parser.EndElementHandler = lambda name: stack.pop()
    parser.Parse(data, True)
    if len(spans) != 1 or not DECIMAL.fullmatch(fields["vel.z"]):
        raise ValueError("Expected exactly one decimal vel.z")
    return fields, spans[0]


def variant(data, new):
    fields, (begin, end) = emitter(data)
    if (not DECIMAL.fullmatch(new) or not math.isfinite(float(new))
            or float(fields["vel.z"]) == float(new)):
        raise ValueError("Expected a different decimal vel.z")
    result = data[:begin] + new.encode("ascii") + data[end:]
    if emitter(result)[0] != {**fields, "vel.z": new}:
        raise ValueError("Failed to change vel.z")
    return result


def rehearse(roots, base, new, out=None):
    row, = (r for r in inventory() if r["relative_path"] == UPDATE.as_posix())
    expected = {"ce": CE_SHA256, "ff": row["sha256_ff512"], "g5": row["sha256_g5"]}
    inputs, fields, report = {}, {}, {}
    for name, root in roots.items():
        path = ASSET if name == "ce" else UPDATE
        data = checked_path(root, path).read_bytes()
        sha = digest(data)
        match = "exact"
        if sha != expected[name]:
            # Only the published FF source tree has an alternate LF representation.
            if (name != "ff" or b"\r" in data
                    or digest(data.replace(b"\n", b"\r\n")) != expected[name]):
                raise ValueError(f"Unexpected {name} SHA-256")
            match = "CRLF"
        inputs[name] = data
        fields[name], _ = emitter(data)
        report[name] = dict(sha256=sha, match=match, z=fields[name]["vel.z"])

    source = inputs[base]
    reference = fields[base]
    for name, attrs in fields.items():
        report[name]["different_from_base"] = sorted(
            k for k in attrs.keys() | reference.keys() if attrs.get(k) != reference.get(k))
    changed = variant(source, new)
    rollback_test(ASSET, source, changed)
    result = dict(campaign="IV", path=ASSET.as_posix(), inputs=report, base=base,
                  field="vel.z", old=report[base]["z"], new=new, sha256=digest(changed),
                  rollback=["absent", "original"])
    if out is not None:
        export(out, roots, ASSET, changed, result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ce", type=Path, help="CE copy containing pc/")
    parser.add_argument("--ff", type=Path, help="FusionFix 5.1.2 data/ containing update/")
    parser.add_argument("--g5", type=Path, help="G5 copy containing update/")
    parser.add_argument("--base", choices=("ce", "ff", "g5"), required=True)
    parser.add_argument("--z", required=True, help="Trial value, for example --z=-20.000000")
    parser.add_argument("--out", type=Path, help="Keep variant and manifest in a new temporary directory")
    args = parser.parse_args()
    roots = {k: v for k in ("ce", "ff", "g5") if (v := getattr(args, k)) is not None}
    if args.base not in roots:
        parser.error("Supply the base directory")
    try:
        print(json.dumps(rehearse(roots, args.base, args.z, args.out), indent=2))
    except (OSError, ValueError, expat.ExpatError) as error:
        parser.error(str(error))
