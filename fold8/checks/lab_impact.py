"""Check a FoldPark pair contact and report monotonic poll bounds for an A/A pair."""
import argparse
import csv
import json
import math
from pathlib import Path
import re

FIELDS = ("observed_ns end_ns frame x y z speed cam_x cam_y cam_z rot_x rot_y rot_z fov "
          "weather minute mission other_vehicle_slots event game_ms issued touch").split()
CARS = "gap_cm a_cms b_cms hp_a hp_b source".split()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def observe(folder, mode):
    result = (folder / "fold-park.result").read_text()
    ok = re.fullmatch(r"OK [1-9][0-9]* ([1-9][0-9]*)\n", result)
    require(ok, "failed or incomplete run " + result.strip()[:160])
    for name in ("fold-park", "fold-park.result.tmp"):
        path = folder / name
        require(not path.exists() and not path.is_symlink(), "unconsumed or unfinished request")

    samples = []
    with (folder / "fold-park.csv").open(newline="") as stream:
        reader = csv.reader(stream, strict=True)
        fields = FIELDS + CARS
        require(next(reader, []) == fields, "wrong park schema")
        for words in reader:
            require(len(words) == len(fields) and words[18] == mode, "wrong event")
            a, b, frame = map(int, words[:3])
            values = list(map(float, words[3:14]))
            weather, minute, mission, traffic = map(int, words[14:18])
            game, issued, touch = map(int, words[19:22])
            require(0 < a <= b < a+500_000_000 and 0 <= game < 2**32 and 0 <= frame < 2**32,
                    "invalid observation bounds")
            if not samples:
                t0, g0, advanced = a, game, a
            else:
                require(frame > prev_frame and prev_end < a < prev_start+500_000_000,
                        "missing or repeated polls")
                require((game-prev_game) % 2**32 < 500, "game clock discontinuity")
                if game != prev_game:
                    advanced = a
                require(a-advanced < 500_000_000, "simulation stalled")
            prev_frame, prev_start, prev_end, prev_game = frame, a, b, game
            require((weather, minute, mission) == (0, 889, 0) and 0 <= traffic < 16384,
                    "world changed")
            require(all(map(math.isfinite, values)) and 0 <= values[3] <= .1
                    and math.dist(values[:3], (957.04, -634.25, 13.63)) <= .1
                    and math.dist(values[4:7], (952.60, -637.16, 14.94)) <= .15
                    and all(abs(v-centre) <= limit for v, centre, limit in
                            zip(values[7:], (-4.13, 0, -51.5, 45), (.25, .25, .8, .1))),
                    "unexpected camera or car")
            samples.append(dict(ns=[a, b], frame=frame, game_ms=(game-g0) % 2**32,
                                issued=issued, touch=touch, camera=values[4:], others=traffic))
            samples[-1].update(zip(CARS, map(int, words[22:])))
    require(samples, "no observations")
    trigger = next((i for i, s in enumerate(samples) if s["game_ms"] >= 5000), None)
    require(trigger is not None, "no ready interval")
    require(len(samples) == int(ok[1]) and 14_500_000_000 <= a-t0 < 15_500_000_000,
            "incomplete observation window")
    return impact(mode, samples, trigger)


def impact(mode, rows, launch):
    """Keep the contact, response and last motion separate from the speed request."""
    at = rows[launch]
    still = mode == "still"
    for i, r in enumerate(rows):
        require(not i or r["others"] >= 2, "fewer vehicle slots than the pair")
        require(0 <= r["source"] <= 3 and r["touch"] in (0, 1)
                and 0 <= r["gap_cm"] <= 4000 and 0 <= min(r["hp_a"], r["hp_b"])
                and max(r["hp_a"], r["hp_b"]) <= 9999
                and 0 <= min(r["a_cms"], r["b_cms"]) <= max(r["a_cms"], r["b_cms"]) <= 5000,
                "invalid car observation")
        if i <= launch or still:
            require(not (r["touch"] or r["source"]), "unexpected early contact")
            if r["game_ms"] >= at["game_ms"]-750:
                require(925 <= r["gap_cm"] <= 995 and max(r["a_cms"], r["b_cms"]) <= 20,
                        "cars not settled")
    activity = [r["others"] for r in rows[launch:] if r["game_ms"]-at["game_ms"] <= 1000]
    report = dict(mode=mode, window_ns=[rows[0]["ns"][0], rows[-1]["ns"][1]],
                  cue_ns=at["ns"], camera=at["camera"], others=at["others"],
                  traffic_range=[min(activity), max(activity)])
    require(rows[-1]["game_ms"] >= 8000, "missing observation after launch")
    contacts = [i for i, r in enumerate(rows) if r["touch"]]
    require(all(not r["source"] and (r["hp_a"], r["hp_b"]) == (at["hp_a"], at["hp_b"])
                for r in rows[launch:contacts[0] if contacts else None]), "damage before contact")
    if still:
        require(not any(r["issued"] for r in rows), "unexpected launch")
        return dict(report, touch_samples=0)

    require(contacts, "missing pair contact")
    first = contacts[0]
    hit = rows[first]
    moving = [r for i, r in enumerate(rows[launch+1:first], launch+1)
              if r["gap_cm"] < min(880, rows[i-1]["gap_cm"]) and min(r["a_cms"], r["b_cms"]) >= 700]
    require(moving and moving[-1] is rows[first-1] and 300 <= hit["gap_cm"] <= 560,
            "no verified approach")
    incoming = moving[-1]["a_cms"] + moving[-1]["b_cms"]
    dt = hit["game_ms"]-moving[-1]["game_ms"]
    require(0 < dt <= 200 and (moving[-1]["gap_cm"]-hit["gap_cm"]-50)*2000 <= 3*incoming*dt,
            "discontinuous approach")
    for i, j in zip(contacts, contacts[1:]):
        require(rows[j]["game_ms"]-rows[i]["game_ms"] <= 150 and
                not any(r["gap_cm"] >= 550 for r in rows[i+1:j]), "repeat impact")
    losses = [(incoming-r["a_cms"]-r["b_cms"], i) for i, r in enumerate(rows[first:], first)
              if r["game_ms"]-hit["game_ms"] <= 200]
    peak_loss, peak = max(losses, key=lambda pair: pair[0])
    response = next((i for loss, i in losses if loss >= 600), None)
    require(response is not None and
            rows[response]["game_ms"]-at["game_ms"] <= 1000, "no timely collision response")
    require(all(r["issued"] == (2 if i == launch else 0) for i, r in enumerate(rows)),
            "wrong impact sequence")
    last = max([response-1] + [i for i, r in enumerate(rows) if max(r["a_cms"], r["b_cms"]) > 50])
    require(last+1 < len(rows) and rows[-1]["game_ms"]-rows[last+1]["game_ms"] >= 3000,
            "no stable rest after collision")
    return dict(report, start_ns=moving[0]["ns"], contact_ns=hit["ns"],
                response_ns=rows[response]["ns"], first_peak_ns=rows[peak]["ns"],
                recovery_ns=rows[last+1]["ns"], to_rest_ms=rows[last+1]["game_ms"]-hit["game_ms"],
                approach_cms=incoming, contact_cm=hit["gap_cm"],
                to_contact_ms=hit["game_ms"]-at["game_ms"],
                speed_loss_cms=incoming-rows[response]["a_cms"]-rows[response]["b_cms"],
                peak_loss_cms=peak_loss,
                hp_loss=[at[k]-min(r[k] for r in rows[first:]) for k in ("hp_a", "hp_b")],
                touch_samples=len(contacts))


def compare(a, b):
    require(a["mode"] == b["mode"] == "crash" and
            (a["window_ns"][1] < b["window_ns"][0] or b["window_ns"][1] < a["window_ns"][0]),
            "need two independent runs of the same event")
    x, y = a["camera"], b["camera"]
    require(math.dist(x[:3], y[:3]) <= .15 and abs(x[6]-y[6]) <= .1 and
            max(abs(i-j) for i, j in zip(x[3:6], y[3:6])) <= 1.2, "camera mismatch")
    require(max(abs(x-y) for x, y in zip(a["traffic_range"], b["traffic_range"])) <= 2,
            "other vehicle count mismatch around launch")
    require(abs(a["others"]-b["others"]) <= 2, "other vehicle count mismatch")
    for field, limit in (("approach_cms", 200), ("contact_cm", 50), ("to_contact_ms", 100),
                         ("speed_loss_cms", 300), ("peak_loss_cms", 300), ("to_rest_ms", 500)):
        require(abs(a[field]-b[field]) <= limit, field + " mismatch")
    require(max(abs(x-y) for x, y in zip(a["hp_loss"], b["hp_loss"])) <= 50, "damage mismatch")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("still", "crash"))
    cli.add_argument("run", nargs="+", type=Path)
    args = cli.parse_args()
    if len(args.run) > 2 or (args.mode == "still" and len(args.run) != 1):
        cli.error("give one negative control, one event or one pair")
    results = []
    for path in args.run:
        try:
            results.append(observe(path, args.mode))
        except (ValueError, OSError, csv.Error) as exc:
            results.append({"failure": str(exc)})
    problem = None
    if any("failure" in run for run in results):
        problem = "incomplete or failed attempt"
    elif len(results) == 2:
        try:
            compare(*results)
        except ValueError as exc:
            problem = str(exc)
    print(json.dumps({"attempts": results, "rejection": problem}, indent=2))
    return int(bool(problem))


if __name__ == "__main__":
    raise SystemExit(main())
