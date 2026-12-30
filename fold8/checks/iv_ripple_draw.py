"""Cross-check CE's ripple submissions against the captured D3D9 strips in a 953 take.

This is an observed signature for the audited stock CE shaders, not a visibility test.
Frame numbers join the scene and FoldInputs. Only accept an unambiguous exact game
time match within the corresponding capture interval in log order.
"""
import argparse
import csv
import json
import math
from pathlib import Path
import re
import struct

import frame_diff
import iv_trial
import pass953_inspect as pilot
from pass953_inspect import require

# Bytes and FNV halves, independent of native object IDs and draw ordinal.
VS = (5116, 2888178491, 1519714185)
PS = (724, 1349591969, 510208360)

# Other waterFx pairs from deferred_lighting.fxc (VS 16, PS 28). The FP16
# probe skips these, so neither a clean control nor a single draw is proven.
# A program pair alone does not identify a file or the active mod pack.
ATI_PS = (908, 2754349738, 3477326547)
FF512 = (4848, 870222943, 2904463661), (588, 3588255875, 2476710363)
OTHER_WATER = {
    (VS, ATI_PS),  # CE atidx10
    ((2796, 3346524753, 2597337458), ATI_PS),  # CE low_ati
    ((5332, 3496181133, 136546581), (812, 2520579936, 497133532)),  # CE nv6/nv7
    FF512,
}


class UnexpectedWaterProgram(ValueError):
    """A known water program outside the audited capture profile."""


def ff512_foot(events, *, frustum=None):
    """One Mac step sample from frame_diff.read. Contact and visibility are separate checks."""
    require(not events[-1].hr, "failed present")
    matches = []
    for draw in frame_diff.draws(events):
        call, states = draw.call, draw.states
        if call.op != "dev_draw_primitive" or call.args[1] != 5:
            continue
        require("state.shader" in states and not any(e.hr for e in states.values()),
                "incomplete strip state")
        shader = states["state.shader"]
        depth = states["state.depth"].args
        if depth[11:15] != (1, 3, 0, 0xF0):
            continue
        pair = shader.args[1:4], shader.args[5:8]
        if pair not in OTHER_WATER and pair != (VS, PS):
            continue
        s0, s1 = states["state.tex"].args[:2]
        require(pair == FF512 and not call.hr and call.args[2:4] == (0, 4)
                and states["state.rt01"].args[0] and depth[0]
                and states["state.vb0"].args[2] == 36 and s0 and s1 and s0 != s1
                and depth[6:9] == (1, 0, 4) and states["state.viewport"].args[11:15] == (1, 5, 6, 1),
                "unexpected FF foot strip")
        # Snapshot::shaders emits this sample before state.tex on the draw thread.
        tex = states["state.tex"]
        samples = [e for e in events[shader.seq:tex.seq-1]
                   if e.tid == call.tid and e.op == "inputs.ps209"]
        require(len(samples) == 1 and not samples[0].hr and len(samples[0].args) == 4,
                "missing or ambiguous waterFx c209")
        clip = struct.unpack("<4f", struct.pack("<4I", *samples[0].args))
        x, y, ratio, near = clip
        require(all(map(math.isfinite, clip)) and near > 0 and ratio > 1
                and math.isclose(x*near, 1, rel_tol=2e-5)
                and math.isclose(y*math.log2(ratio), 1, rel_tol=2e-5), "invalid waterFx c209")
        if frustum is not None:
            require(math.isclose(near, frustum[0], rel_tol=2e-5) and
                    math.isclose(near * ratio, frustum[1], rel_tol=2e-5),
                    "waterFx depth differs from the street camera")
        matches.append(draw)
    require(len(matches) == 1, "missing or ambiguous FF foot strip")
    return matches[0]


def strips(draws):
    for draw in draws:
        call, states = draw.call, draw.states
        if call.op != "dev_draw_primitive" or call.args[1] != 5:  # D3DPT_TRIANGLESTRIP
            continue
        require("state.shader" in states, "missing strip state")
        shader = states["state.shader"].args
        depth = states["state.depth"].args
        if depth[11:15] != (1, 3, 0, 0xF0):
            continue
        pair = shader[1:4], shader[5:8]
        if pair != (VS, PS):
            start, count = call.args[2:4]
            if not start and 4 <= count <= 286 and (count + 2) % 6 == 0 and pair in OTHER_WATER:
                raise UnexpectedWaterProgram(
                    f"frame {call.frame} draw {draw.number}: unexpected waterFx VS/PS {pair}")
            continue
        require(call.hr == 0 and states["state.vb0"].args[2] == 36 and
                states["state.rt01"].args[1:4] == (2040, 1540, 113) and
                depth[6:9] == (1, 0, 4) and states["state.viewport"].args[11:15] == (1, 5, 6, 1),
                "unexpected ripple draw result or state")
        yield draw


def correlate(frame, ms, draws, submissions, enabled):
    matches = list(strips(draws))
    row = dict(frame=frame, game_ms=ms, draws=len(matches))
    if not enabled:
        require(not submissions and not matches, "unexpected ripple in control")
        return row
    require(len(matches) == len(submissions) == 1, "missing or ambiguous submit or draw")
    draw, submit = matches[0], submissions[0]
    require(submit["ms"] == ms, "wrong game time")
    wheels, feet, total, vertices = (int(submit[k]) for k in ("wheels", "feet", "total", "vertices"))
    primitives = draw.call.args[3]
    require(0 < wheels <= 36 and 0 <= feet <= 12 and wheels + feet <= total <= 48
            and vertices == 6 * total == primitives + 2, "wrong wave or strip size")
    return dict(row, draw=draw.number, wheels=wheels, feet=feet, total=total,
                vertices=vertices, primitives=primitives)


def audit(take):
    capture = pilot.inspect(take)
    frames = capture["captured_frames"]
    with pilot.regular(take / "fold-pass953.csv").open(newline="", encoding="ascii") as src:
        times = {int(r["frame"]): int(r["game_ms"]) for r in csv.DictReader(src)}
    require(len({times[n] for n in frames}) == len(frames), "ambiguous scene times")
    log = pilot.regular(take / "run.log").read_text(errors="replace")
    markers = list(re.finditer(r"\[FoldTrace\] frame=(\d+) events=(\d+) dropped=0 capture=ok\b", log))
    require([int(m[1]) for m in markers] == frames + capture.get("foot_frames", []), "mismatched capture log")
    events = iv_trial.parse(log.splitlines())
    enabled = events["ripple_start"] == [{"enabled": "1"}]
    iv_trial.startup(events, "ripples" if enabled else "stock")
    if not enabled:
        require(not events["ripple_submit"], "control contains submissions")
    report = []
    previous = 0
    for frame, marker in zip(frames, markers[:len(frames)], strict=True):
        records = frame_diff.read(take / "trace" / f"{frame}.bin")
        require(len(records) == int(marker[2]), "log and binary event counts disagree")
        ms = times[frame]
        candidates = [s for s in events["ripple_submit"] if s["ms"] == ms]
        window = iv_trial.parse(log[previous:marker.start()].splitlines())
        require(candidates == [s for s in window["ripple_submit"] if s["ms"] == ms],
                "submit outside capture interval")
        report.append(correlate(frame, ms, frame_diff.draws(records), candidates, enabled))
        previous = marker.end()
    return dict(ripples=enabled, frames=report, pixel_visibility_checked=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--take", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(audit(args.take), separators=(",", ":")))
    except UnexpectedWaterProgram as error:
        parser.exit(1, json.dumps(dict(status="unexpected_water_program", detail=str(error))) + "\n")
    except (OSError, ValueError, KeyError, csv.Error, IndexError):
        parser.exit(1, '{"status":"invalid_or_unmatched"}\n')
