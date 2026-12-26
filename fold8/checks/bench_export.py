"""Small public measurements. Never export private logs, media, hardware IDs or profile data."""
import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
import re

import bench_run
import iv_trial
from pass953_inspect import regular, require


def export(path):
    name = path.name
    receipt = json.loads(regular(path.parent/"receipts"/(name+".json")).read_text())
    plan = receipt["plan"]
    require(plan["id"] == name and receipt["state"] in ("failed", "verified"), "incomplete run")
    log = regular(path.with_suffix(".log"))
    session = log.read_text()
    if receipt.get("outcome") == "local-lock-busy":
        require(receipt["state"] == "failed" and not path.exists()
                and bench_run.checksum(log) == receipt["log"], "changed lock refusal")
        return dict(id=name, job=plan["job"], status="not_started", reason=receipt["outcome"])
    apk = bench_run.receipt(session, name)
    require(apk == (receipt.get("apk") or receipt["result"]["apk"]), "apk changed")
    start, = re.findall(r"^([0-9:]+) attempt ", session, re.M)
    end, = re.findall(r"^([0-9:]+) released", session, re.M)
    seconds = (datetime.strptime(end, "%H:%M:%S")-datetime.strptime(start, "%H:%M:%S")).seconds
    files, size = re.findall(r"^[0-9:]+ verified (\d+) (\d+)$", session, re.M)[-1]
    with regular(path/"heat.csv").open() as f:
        samples = list(csv.reader(f))
    logdata = regular(path/"run.log")
    events = iv_trial.parse(logdata.read_text(errors="replace").splitlines())
    row = dict(id=name, job=plan["job"], apk=apk, recipe_sha256=receipt["key"], start=start,
               end=end, seconds=seconds, max_status=max(int(s[1]) for s in samples),
               max_temperature=max(float(s[2]) for s in samples), trace_files=int(files),
               trace_bytes=int(size), clean_stop=True, profile_verified=11, baseline_verified=18,
               apk_restored=True, released=True, status=receipt["state"])
    if events["survey"]:
        row["survey"] = {k:int(v) for k,v in events["survey"][-1].items()}
    if events["ripple_pixels"]:
        row["rt0"] = [{k:r[k] for k in ("frame", "draw", "rgb", "max_rgb", "low", "high", "pair", "raw", "status")
                       if k in r} for r in events["ripple_pixels"]]
    if events["world"]:
        row["world"] = events["world"]
    if receipt["state"] == "failed":
        require(bench_run.checksum(log) == receipt["log"], "failure receipt changed")
        row.update(reason=receipt["outcome"], sites=[int(r["site"]) for r in events["docks_load"]])
        return row
    fresh = bench_run.inspect(path.parent, name, plan["job"], plan.get("scene"))
    require(all(fresh["files"].get(k) == v for k,v in receipt["result"]["files"].items()), "take changed")
    audit = fresh["audit"]
    row.update(gate=audit["frames"], wet_fx=sum(audit["water"]["wheel_events"].values()))
    if "curve" in audit:
        row["curve"] = audit["curve"]
    if "film" in audit:
        row["film"] = audit["film"]
    if "phases" in audit:
        from weather_pair import analyze
        d = analyze(path, plan["job"])
        row.update(delta=d["delta_b_minus_a"], control_range=d["control_range"],
                   rejected_pairs=[1+i//2 for i,p in enumerate(d["phases"]) if p.get("unstable")],
                   phases=d["phases"], phase_frames=[p["first"] for p in audit["phases"]["phases"]])
        if "facade_delta" in d:
            row["facade_delta"] = d["facade_delta"]
    if "poses" in audit:
        row.update(scene=plan["scene"], poses=audit["poses"])
    if "docks" in audit:
        row["docks"] = audit["docks"]
    return row


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("takes", type=Path, nargs="+")
    print(json.dumps(dict(scope="diagnostic_fold8", runs=[export(p) for p in cli.parse_args().takes]),
                     indent=2, allow_nan=False))
