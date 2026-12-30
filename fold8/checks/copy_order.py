"""Find FullScreenCopy2 sprite submissions in de-identified Front-Order CSVs.

Contract: a045d06, runtime/native_overrides/ce_copy_order.c. The renderer
submitting a textured quad establishes demand, not the final pixel result.
Neither an empty report nor an unmatched event authorizes a discard.
"""
import argparse
from collections import Counter
import csv
from dataclasses import dataclass
import json
from pathlib import Path

from playground_perfetto import ACTIONS, rows

FRAMES = "frame ns draws inputs hr events dropped"


def actions(folder):
    """Keep FoldTrace recorder order, including ties. Validate non-copy actions too."""
    frames = rows(folder / "frames.csv", FRAMES, None)
    events = rows(folder / "actions.csv", ACTIONS, "op")
    last = count = 0
    for count, f in enumerate(frames, 1):
        if (count != f["frame"] or not last < f["ns"] < 2**63 or
                f["hr"] or f["dropped"] or f["events"]):
            raise ValueError(f"invalid or incomplete frame {count}")
        for _ in range(f["inputs"]):
            row = next(events, None)
            if (not row or row["frame"] != count or not row["op"] or
                    not last <= row["ns"] <= f["ns"]):
                raise ValueError(f"missing or misordered action at frame {count}")
            last = row["ns"]
            if row["op"].startswith("copy."):
                yield row
            elif (row["op"], row["a"], row["b"]) not in (
                    ("input.other", 0, 0), ("input.button", 7, 0), ("input.button", 7, 1)):
                raise ValueError(f"unrecognized input at frame {count}")
        last = f["ns"]
    if not count:
        raise ValueError("empty frame history")
    # Present can return before the enclosing queue ends. Retain the queue
    # boundaries on that last, unfinished frame for pairing only.
    for row in events:
        if (row["frame"] != count + 1 or row["op"] not in ("copy.queue", "copy.end")
                or not last <= row["ns"] < 2**63):
            raise ValueError("unexpected action past last complete frame")
        last = row["ns"]
        yield dict(row, tail=True)


@dataclass(frozen=True)
class Write:
    frame: int
    tid: int
    queue: int
    ns: int
    # Snapshot before the operation. Later reads cannot change the prediction.
    pending: frozenset


def analyze(events):
    """Follow one target generation at a time. Never emit handles or thread IDs."""
    counts = Counter()
    queues = Counter()
    witnesses = []
    requests = {}
    generation = target = allocator = 0
    queue = writing = version = binding = None
    written_ns = 0
    bound = False
    staged = []
    for serial, row in enumerate(events, 1):
        frame, op, raw, tex = (row[k] for k in ("frame", "op", "a", "b"))
        tid, detail = raw >> 16, raw & 0x7fff
        if row.get("tail"):
            counts["tail_boundaries"] += 1
        if not tid or raw & 0x8000:
            raise ValueError(f"unknown thread or paused copy at frame {frame}")
        if (op in ("copy.queue", "copy.end") and tex or
                op in ("copy.alloc", "copy.scene", "copy.settings", "copy.other") and (detail or tex) or
                op == "copy.target" and detail):
            raise ValueError(f"unexpected marker payload at frame {frame}")
        if op == "copy.queue":
            if queue or detail > 1:
                raise ValueError(f"ambiguous queue at frame {frame}")
            queues[tid] += 1
            if not row.get("tail"):
                counts["queue_starts"] += 1
            queue = (tid, detail)
        elif op == "copy.end":
            if queue != (tid, detail) or writing or binding:
                raise ValueError(f"unpaired queue end at frame {frame}")
            # A request refers to a particular execution of this bank, not
            # the next occupant of the same slot after the bank is recycled.
            requests = {k: v for k, v in requests.items() if k >> 8 != detail}
            witnesses.extend(staged)
            staged.clear()
            queue = None
        elif op == "copy.alloc":
            if allocator or writing or binding:
                raise ValueError(f"overlapping target operation at frame {frame}")
            allocator, target, version = tid, 0, None
            requests.clear()
        elif op == "copy.target":
            if allocator != tid or not tex:
                raise ValueError(f"unpaired target at frame {frame}")
            generation += 1
            allocator, target = 0, tex
        elif op in ("copy.front", "copy.sprite"):
            if detail >> 8 > 1 or detail & 255 >= 200:
                raise ValueError(f"invalid slot at frame {frame}")
            if queue and queue[1] == detail >> 8:
                raise ValueError(f"producer on active bank at frame {frame}")
            # Repeated slots in a single bank have ambiguous provenance.
            if detail in requests:
                requests[detail] = None
            else:
                valid = op == "copy.front" and target == tex != 0
                requests[detail] = (serial, frame, row["ns"]) if valid else None
        elif op == "copy.write":
            if writing or binding or not queue or tid != queue[0]:
                raise ValueError(f"ambiguous write at frame {frame}")
            version = None
            pending = frozenset(r for r in requests.values() if r)
            writing = (tid, detail, tex, Write(frame, tid, queues[tid], row["ns"], pending))
        elif op == "copy.written":
            if not writing or writing[:3] != (tid, detail, tex):
                raise ValueError(f"unpaired write at frame {frame}")
            if target == tex != 0 and detail == 10:
                version = writing[3]
                written_ns = row["ns"]
                counts["target_writes"] += 1
            writing = None
        elif op == "copy.sprite.bind":
            if (binding or writing or not queue or tid != queue[0] or
                    detail >> 8 > 1 or detail & 255 >= 200):
                raise ValueError(f"ambiguous sprite bind at frame {frame}")
            request = requests.pop(detail, None)
            if detail >> 8 != queue[1] or tex != target:
                request = None
            binding = (tid, detail, tex, request)
            bound = False
        elif op == "copy.bound":
            if not binding or bound or binding[:3] != (tid, detail, tex):
                raise ValueError(f"mismatched bind at frame {frame}")
            bound = True
        elif op == "copy.sprite.draw":
            if not binding or not bound:
                raise ValueError(f"missing completed bind at frame {frame}")
            if (binding[0] == tid and binding[2] == tex and detail == 4 and
                    binding[3] and version and version.tid == tid):
                req = binding[3]
                staged.append(dict(generation=generation, request_frame=req[1],
                                   write_frame=version.frame, draw_frame=frame,
                                   write_queue=version.queue, draw_queue=queues[tid],
                                   pending_at_write=req in version.pending,
                                   request_to_write_start_ns=version.ns - req[2],
                                   request_to_written_ns=written_ns - req[2],
                                   request_to_draw_ns=row["ns"] - req[2]))
            else:
                counts["unlinked_draws"] += 1
            binding, bound = None, False
        elif op in ("copy.scene", "copy.settings", "copy.other"):
            continue
        else:
            # A camera command resolves its source later. Do not mix the
            # camera protocol, failed draws or a newer observer into this one.
            raise ValueError(f"unsupported copy event at frame {frame}")
    if queue or writing or allocator or binding:
        raise ValueError("incomplete copy sequence")
    return dict(target_generations=generation, counts=dict(counts),
                sprite_witnesses=witnesses, unobserved_demand="unknown")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path, help="directory with frames.csv and actions.csv")
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(actions(args.trace)), indent=2))
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
