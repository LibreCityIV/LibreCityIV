"""Render one isolated CLEO drive or extract its IVTEST records. No device I/O."""
import argparse
import json
from pathlib import Path
import re
import sys

TEMPLATE = Path(__file__).with_name("drive.js.in")


def render(run, epoch_ms):
    if not re.fullmatch(r"IVRef[0-9a-f]{12}", run):
        raise ValueError("use a fresh IVRef token with 12 lowercase hex digits")
    if type(epoch_ms) is not int or not 10**12 <= epoch_ms < 10**13:
        raise ValueError("expected device Unix time in milliseconds")
    source = TEMPLATE.read_text(encoding="utf-8")
    if source.count("__RUN__") != 1 or source.count("__EXPIRES__") != 1:
        raise ValueError("unexpected template")
    return source.replace("__RUN__", run).replace("__EXPIRES__", str(epoch_ms + 600_000))


def records(lines, run):
    """CLEO can log IVTEST followed by JSON inside one more quoted string."""
    rows = []
    for line in lines:
        _, marker, raw = line.partition("IVTEST ")
        if not marker:
            continue
        if raw.startswith('{\\'):
            raw = json.loads('"' + raw)
        row = json.loads(raw)
        if not isinstance(row, dict):
            raise ValueError("invalid IVTEST record")
        if row.get("run") == run:
            if row.get("seq") != len(rows) + 1 or (rows and rows[-1]["phase"] == "released"):
                raise ValueError("incomplete or repeated run")
            rows.append(row)
    if not rows or rows[-1].get("phase") != "released":
        raise ValueError("no complete record for this run")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, help="unique IVRef token for this trial")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--epoch-ms", type=int, help="render script using current device time")
    action.add_argument("--log", type=Path, help="read a closed CLEO Redux log")
    args = parser.parse_args()
    try:
        if args.log is None:
            sys.stdout.write(render(args.run, args.epoch_ms))
        else:
            with args.log.open(encoding="utf-8") as src:
                rows = records(src, args.run)
            print(json.dumps(rows, allow_nan=False))
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
