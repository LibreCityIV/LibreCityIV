"""Make a private offline contact sheet of time-linked get-up attempts."""
import argparse
import json
from pathlib import Path

from bench_run import inspect, checksum
from pass953_inspect import require
from weather_pair import png


def gallery(takes, out):
    items = []
    result = []
    for take in takes:
        log = take.parent/"receipts"/(take.name+".json")
        receipt = json.loads(log.read_text())
        plan = receipt["plan"]
        require(receipt["state"] == "verified" and plan["id"] == take.name and
                plan["job"] in ("wall", "wall-off"), "not a verified series")
        fresh = inspect(take.parent, take.name, plan["job"], plan["scene"])
        require(receipt["result"]["apk"] == fresh["apk"] and
                all(fresh["files"].get(k) == v for k, v in receipt["result"]["files"].items()),
                "sources changed")
        for i, row in enumerate(fresh["audit"]["poses"]):
            control = plan["job"] == "wall-off"
            blocked = any(r.get("standing") == "0" or r.get("sweep") == "0" and "clip" in r
                          for r in row["decisions"])
            require(len(row["stock"]) == 1 and len(row["final"]) == (0 if control else 1),
                    "ambiguous or missing selector")
            changed = not control and row["stock"] != row["final"]
            item = dict(run=take.name, case=i+1, blocked=blocked, control=control, changed=changed, **row)
            items.append(dict(**item, images=[png(take/"trace"/f["file"]) for f in row["frames"]]))
            result.append(item)
    template = Path(__file__).with_suffix(".html").read_text()
    require(not out.resolve().is_relative_to(Path(__file__).resolve().parents[2]), "private gallery only")
    with out.open("x", encoding="utf-8") as f:
        f.write(template.replace("__DATA__", json.dumps(items, allow_nan=False).replace("<", "\\u003c")))
    return dict(poses=result, control=sum(i["control"] for i in items),
                blocked=sum(i["blocked"] for i in items), changed=sum(i["changed"] for i in items),
                gallery_sha256=checksum(out))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("takes", type=Path, nargs="+")
    cli.add_argument("--html", required=True, type=Path)
    args = cli.parse_args()
    print(json.dumps(gallery(args.takes, args.html), allow_nan=False, indent=2))
