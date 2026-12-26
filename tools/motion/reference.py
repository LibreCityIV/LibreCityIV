"""Run optional offline comparisons against a local Delirium data library."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import roster

HERE = Path(__file__).resolve().parent
REV = "23aea85bc761c11b6d3798725ef42364e31ffeb4"


def prepare(source, work, *, fetch=False, test=False):
    def git(*args):
        return subprocess.check_output(["git", "-C", source, *args], text=True).strip()

    lib = "crates/delirium-data"
    if (git("rev-parse", "HEAD") != REV or not (source / lib / "Cargo.toml").is_file()
            or git("status", "--porcelain", "--untracked-files=all", "--", "Cargo.toml", lib)):
        raise ValueError(f"expected a clean delirium-data checkout at {REV}")

    def quote(path):
        return json.dumps(str(path), ensure_ascii=False)

    (work / "Cargo.toml").write_text(f"""
[package]
name = "motion-reference"
version = "0.1.0"
edition = "2024"
publish = false
[[bin]]
name = "motion-reference"
path = {quote(HERE / 'reference.rs')}
[dependencies]
delirium-data = {{ path = {quote(source / lib)} }}
[profile.dev]
opt-level = 1
debug = false
[workspace]
""", encoding="utf-8")
    if fetch:
        subprocess.run(["cargo", "fetch"], cwd=work, check=True)
        return
    target = work / "out"
    command = "test" if test else "build"
    result = subprocess.run(["cargo", command, "--offline", "--quiet", "--target-dir", target],
                            cwd=work, stderr=subprocess.PIPE, text=True)
    if result.returncode:
        raise ValueError(f"offline {command} failed\n" + result.stderr[-1500:])
    if not test:
        return target / "debug/motion-reference"


def inputs(game, updates, dictionaries):
    ce = json.loads((HERE.parents[1] / "fold8/ce.json").read_bytes())
    exe = (game / "GTAIV.exe").resolve(strict=True)
    if exe.stat().st_size != ce["size"] or hashlib.sha256(exe.read_bytes()).hexdigest() != ce["sha256"]:
        raise ValueError("expected the pinned PC CE input")
    args = [exe]
    base = roster.paths(game)
    for root in [None, *updates]:
        files = base if root is None else {**base, **roster.paths(root)}
        roster.check_bindings(files["default.dat"].read_bytes())
        args.extend(files[k].resolve(strict=True) for k in ("meleeanims.dat", "action_table.csv"))
    args.append("--")
    for path in dictionaries:
        if path.suffix.lower() != ".wad" or not path.is_file():
            raise ValueError("supply a loose .wad player dictionary")
        args.append(path.resolve(strict=True))
    return args


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, required=True, help="trusted Delirium checkout")
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fetch", action="store_true", help="prepare crate cache without any game input")
    mode.add_argument("--test", action="store_true", help="run synthetic transition checks offline")
    mode.add_argument("--game", type=Path)
    cli.add_argument("--update", action="append", type=Path, default=[])
    cli.add_argument("--wad", action="append", type=Path, default=[])
    cli.add_argument("--responses", action="store_true", help="compare unarmed reaction choices on synthetic inputs")
    args = cli.parse_args()
    if not args.game and (args.update or args.wad or args.responses):
        cli.error("--update, --wad and --responses require --game")
    try:
        private = inputs(args.game, args.update, args.wad) if args.game else []
        if args.responses:
            private.insert(0, "--responses")
        with tempfile.TemporaryDirectory(prefix="motion-reference-") as folder:
            work = Path(folder)
            binary = prepare(args.source.resolve(strict=True), work, fetch=args.fetch, test=args.test)
            if binary:
                result = subprocess.run([binary, *private], cwd=work, timeout=90)
                return result.returncode
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as error:
        cli.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
