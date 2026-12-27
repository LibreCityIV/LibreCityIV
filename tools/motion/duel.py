"""Run one private Mac Visual melee take. No phone, manual input or shared save."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys

import guard
import roster
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "macos"))
import bench
from ce_hooks import DODGE, DUEL
from fragment_survey import model_id
import iv_trial


def reaction_edges(rows, results=("DAM_Block_Left_Res", "DAM_Block_Right_Res")):
    """Observed exits from a result, even if a requested follow-up failed."""
    starts = {f"{model_id(name):08x}" for name in results}
    previous = None
    for row in rows:
        player, _ = row["moves"].split(",")
        if previous in starts and player != previous:
            yield dict(ms=row["ms"], before=previous, after=player)
        previous = player


def summarize(events, trial, after_block=False, feint=False):
    iv_trial.startup(events, "stock")
    bench.require(len(events["duel_spawn"]) == 1, "expected one scripted opponent")
    spawn = events["duel_spawn"][0]
    extra = 5*trial + int(after_block or feint) + 2*after_block + int(feint)
    bench.require(int(spawn["rules"]) == 1186 + extra, "wrong live action count")
    rows = events["duel"]
    bench.require(rows and any(r["lock"] == "1" for r in rows), "no lock on the scripted opponent")
    bench.require(events["duel_key"] and events["duel_press"], "no observed CPad press")
    bench.require(events["duel_pose"] and events["duel_choice"], "missing pose or melee decision")
    clips = events["duel_clip"]
    bench.require(clips and all(r["applied"] in ("0,0", "0,1", "1,1") for r in clips),
                  "missing clip or inconsistent task update")
    guard_ids = {f"{model_id('MotionGuard'+kind):08x}" for kind, _, _ in guard.MOVES}
    block = f"{model_id('MotionCover_Res'):08x}"
    added = [r for r in events["duel_choice"] if r["act"] in guard_ids]
    bench.require(all(trial and r["npc"] == "1" and r["result"] == block for r in added),
                  "unexpected guard decision")
    # Continuations need not pass through the idle selector. Report the
    # actual transition in either build, independent of the player's intent.
    straight = reaction_edges(rows, ("Jab_Res", "cross_R_Res"))
    intro = f"{model_id('Block_High_Intro_Res'):08x}"
    # Keep these observations separate. A decision need not play and a
    # candidate contact need not become damage. Repeated polls are samples.
    changes = [r["ms"] for prev, r in zip(rows, rows[1:]) if r["hp"] != prev["hp"]]
    return dict(elapsed_ms=rows[-1]["ms"]-rows[0]["ms"],
                commands=len(events["duel_key"]), press_samples=len(events["duel_press"]),
                choices=dict(Counter(r["act"] for r in events["duel_choice"])),
                recoil_exits=list(reaction_edges(rows)), clip_samples=len(clips),
                applied_ms=[r["ms"] for r in clips if r["applied"] == "0,1"],
                marker_samples=sum(bool(int(r["events"], 16) & 0x200) for r in clips),
                guard_ms=[r["ms"] for r in added], block_samples=sum(r["block"]=="1" for r in rows),
                straight_to_guard_ms=[r["ms"] for r in straight if r["after"] == intro],
                pose_samples=len(events["duel_pose"]), contacts=len(events["duel_contact"]),
                fresh_ms=[r["ms"] for r in events["duel_contact"] if r["known"] == "0"],
                health_change_ms=changes,
                health=[rows[0]["hp"],rows[-1]["hp"]])


def run(config, host, out, trial, drill, after_block=False, profile=None):
    bench.require("GTA4_MAC_MANUAL" not in os.environ, "unset GTA4_MAC_MANUAL")
    bench.require(not out.is_symlink(), "use a new directory")
    out = out.resolve()
    bench.require(not out.exists() and out.parent.is_dir(), "choose a fresh private take outside the clone")
    bench.require(not any((k/".git").exists() for k in out.parents), "do not store takes under Git")
    paths = bench.verify({**config, "runs": str(out), "host": str(host)})
    bench.require(not any(out.is_relative_to(paths[k]) for k in ("vk","support")), "output inside inputs")
    symbols = subprocess.check_output(["xcrun","nm","-g",paths["host"]], text=True)
    bench.require(all(" T ___wrap_"+h+"\n" in symbols for h in DUEL), "build Mac Visual with --duel")
    dodge = " T ___wrap_"+DODGE+"\n" in symbols
    bench.require(not (out.parent/"stop").exists(), "takes paused")
    bench.require(not profile or not (trial or after_block), "use a profile or the individual flags")
    mode = profile or {(False, False): "stock", (True, False): "guard",
                       (False, True): "reply", (True, True): "both"}[trial, after_block]
    table = guard.generate(roster.loose(paths["game"]), mode) if mode != "stock" else None
    recipe = bench.stage(paths,out,"getup","A")
    if table is not None:
        with (out/"motion-guard.csv").open("xb") as f:
            f.write(table)
    inputs = bench.signature(paths,recipe,None,(640,360))
    inputs.update(mode=mode,dodge=dodge,drill=drill)
    meta = dict(status="started", inputs=inputs)
    bench.write(out/"duel.json", meta)
    environment = {"GTA4_MAC_DUEL": mode, "GTA4_MAC_DUEL_INPUT": drill}
    before = {key: os.environ.get(key) for key in environment}
    try:
        os.environ.update(environment)
        bench.record(paths,out,(640,360),325,False)
        frames = bench.recorded_frames(out, inputs["size"])
        events = iv_trial.parse((out/"main.log").read_text(errors="replace").splitlines())
        summary = summarize(events, *guard.options(mode))
        first, last = (int(events["duel"][i]["host_frame"]) for i in (0,-1))
        captured = [r[0] for r in frames if first <= r[0] <= last]
        bench.require(first <= last and captured == list(range(first,last+1)), "incomplete fight recording")
        meta.update(status="recorded", frames=len(frames), observed=summary)
        return summary
    except KeyboardInterrupt:
        meta.update(status="cancelled")
        raise
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, IndexError, subprocess.SubprocessError) as e:
        meta.update(status="failed", reason=str(e))
        raise
    finally:
        for key, value in before.items():
            if value is None:
                os.environ.pop(key,None)
            else:
                os.environ[key] = value
        bench.write(out/"duel.json", meta)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", type=Path, default=bench.CONFIG)
    p.add_argument("--host", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--guard", action="store_true")
    p.add_argument("--after-block", action="store_true", help="enable player replies in the action table")
    p.add_argument("--profile", choices=["stock", *guard.TABLES], help="one table, replaces --guard/--after-block")
    p.add_argument("--input", choices=("early", "close", "counter", "read", "reply", "feint"), default="close")
    args = p.parse_args()
    try:
        observed = run(json.loads(args.config.read_text()), args.host, args.out,
                       args.guard, args.input, args.after_block, args.profile)
        print(json.dumps(observed, indent=2))
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, IndexError, subprocess.SubprocessError) as error:
        p.error(str(error))
