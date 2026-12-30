"""Join precise counts to independently checked FoldInputs draw ordinals."""
import csv


def read(stream):
    reader = csv.reader(stream, strict=True)
    if next(reader, None) != ["frame", "ordinal", "status", "samples"]:
        raise ValueError("invalid alpha-samples.csv header")
    rows = {}
    for frame, ordinal, status, samples in reader:
        if not all(s.isascii() and s.isdigit() for s in (frame, ordinal, samples)):
            raise ValueError("invalid counter")
        key = int(frame), int(ordinal)
        n = int(samples)
        if not min(key) or max(*key, n) > 0xffffffff or key in rows:
            raise ValueError(f"invalid or duplicate sample row {key}")
        rows[key] = status, n
    return rows


def before_tree(rows, frame, first, tree, selected):
    """Return passed samples for selected draws and all draws, excluding the tree.

    The caller verifies the capture, identifies the full MRT interval and
    applies the material, state and resource filters before supplying indices.
    No extrapolation across missing draws, even on the rejected path.
    """
    selected = list(selected)
    if not 0 < first < tree <= 196608 or len(selected) != len(set(selected)) or any(
            not first <= i < tree for i in selected):
        raise ValueError("invalid pre-tree interval or selection")
    passed = {}
    for ordinal in range(first, tree):
        status, n = rows.get((frame, ordinal), ("missing", 0))
        if status != "ok":
            raise ValueError(f"unverified draw {frame}/{ordinal} ({status})")
        passed[ordinal] = n
    if not any(passed.values()):
        raise ValueError("no passing samples in the interval")
    return sum(passed[i] for i in selected), sum(passed.values())
