"""Mac fixture for wave_trial.py. Build in a temporary directory, no game needed."""
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

from wave_trial import analyse, read

HERE = Path(__file__).resolve().parent


def rejected(path):
    try:
        read(path)
    except ValueError:
        return
    raise AssertionError("accepted an invalid trial")


def screen_checks(path):
    seed, rows = read(path)
    for kind, expected in (("normal", "faster"), ("same", "no-large-gain"),
                           ("shape", "unclear"), ("sham", "unclear"), ("reverse", "unclear")):
        with path.open("w") as out:
            print("wave1", seed, len(rows), 1, sep=",", file=out)
            for row in rows:
                data = list(row)
                data[2] = 45
                for i in range(4):
                    label = row[4] ^ (i in (1, 2))
                    b = label if not row[3] or kind == "sham" else row[3] == 2
                    if kind == "reverse" and row[3]:
                        b = not b
                    data[5+2*i:7+2*i] = (8, 128) if b and kind == "shape" else (512, 2)
                    data[15+i] = 600 if b and kind != "same" else 1000
                print(*data, sep=",", file=out)
        assert analyse(path)["screen"] == expected


def main(tmp):
    exe, path = tmp / "wave", tmp / "report.csv"
    flags = ["clang++", "-std=c++20", "-O3", "-fno-trapping-math", "-fno-math-errno",
             "-DFOLD_WAVE_TEST=1", "-DGTA4_FOLD8_CE=1", "-Wl,-dead_strip",
             "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
    for mode in ("on", "off"):
        sp.run([*flags, "-ffp-contract="+mode, HERE / "wave_trial.cpp",
                HERE.parents[1] / "runtime/native_overrides/rage_hash_math.cpp",
                "-o", exe], check=True)
        for arg in ("both", "one", "tiny", "partial", "worker"):
            path.write_bytes(sp.check_output([exe, arg]))
            if arg in ("partial", "worker"):
                rejected(path)
                continue
            seed, (row,) = read(path)
            assert seed == 1092 and row[21] == {"both": 3, "one": 1, "tiny": 0}[arg]
            if arg == "tiny":
                assert row[23:25] == (1, 1)
        path.write_bytes(sp.check_output([exe]))
        result = analyse(path)
        # Exact expected ordinal, mask counts and padded work for the fixture.
        assert (result["groups"], result["through_call"]) == (5807, 1499887)
        audit = result["audit"]
        assert audit["masks_512x2"] == {3: 5121, 1: 69, 0: 611}
        assert (audit["fixed_units"], audit["units"]) == (659924, 742552)
        header, first, *_ = path.read_text().splitlines()
        if mode == "on":
            screen_checks(path)
        path.write_text(header + "\n" + first + "\n")
        rejected(path)
        for field in (0, 3, 4, 10, 15, 20, 21, 26):
            data = first.split(",")
            data[field] = {0: "1", 3: "3", 4: str(1-int(data[4])), 10: "0", 15: "4294967295",
                           20: "3", 21: "4", 26: "1"}[field]
            path.write_text(f"wave1,1909860921,1,1\n{','.join(data)}\n")
            rejected(path)
        print(f"PASS wave {mode}, guest state, proof, single owner and 5807 ordered groups")


if __name__ == "__main__":
    with TemporaryDirectory() as name:
        main(Path(name))
