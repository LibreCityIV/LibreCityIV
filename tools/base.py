"""Materialize the pinned upstream locally. No checkout of upstream history or build scripts."""
import argparse
import hashlib
import io
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PIN = "e5e53dec5d92afdb71127cd19687c65622f50520"
URL = "https://github.com/haha2345/gta4-recomp.git"
LOCK = ROOT / "upstream/sources.txt"
EDITS = ROOT / "upstream/edits"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def manifest():
    entries = {}
    for line in LOCK.read_text().splitlines():
        sha, dest, *source = line.split()
        if (len(source) > 1 or dest in entries or not re.fullmatch("[a-f0-9]{64}", sha)
                or any(not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*", part)
                       for name in [dest, *source] for part in name.split("/"))):
            raise ValueError(f"bad source entry: {line}")
        entries[dest] = (sha, source[0] if source else dest)
    return entries


def load_base(repo):
    raw = subprocess.check_output(["git", "-C", repo, "archive", "--format=tar", PIN])
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        return {f.name: archive.extractfile(f).read() for f in archive if f.isfile()}


def original(files, source, dest):
    # Align code moved between procedures in this exact revision before diff -n.
    lines = files[source].splitlines(keepends=True)
    offsets = {
        "android/app/src/main/cpp/jni_bridge.cpp": [(1710, 1717, 4), (1809, 1811, 4), (1840, 1850, 4)],
        "runtime/d3d9_bridge/dxvk_backend.cpp": [(2290, 2294, 4)],
        "runtime/d3d9_bridge/d3d9_shim.c": [(1763, 1766, 4)],
        "runtime/core/runtime_glue.c": [(220, 225, -4)],
        "tools/lift/lift_inputs.py": [(2697, 2703, -4)],
    }
    for first, last, shift in offsets.get(dest, offsets.get(source, [])):
        for i in range(first - 1, last):
            if lines[i].startswith(b"    "):
                lines[i] = b"    " + lines[i] if shift > 0 else lines[i][4:]
    return b"".join(lines)


def apply(data, delta):
    """Apply RCS diff -n. All coordinates refer to the unmodified input."""
    src = data.splitlines(keepends=True)
    out, pos = [], 0
    patch = io.BytesIO(delta)
    for line in patch:
        match = re.fullmatch(rb"([ad])([0-9]+) ([1-9][0-9]*)\n", line)
        if not match:
            raise ValueError(f"bad edit: {line[:64]!r}")
        op, at, n = match.groups()
        start, count = int(at) - (op == b"d"), int(n)
        if not pos <= start <= len(src) or count > len(src) + len(delta):
            raise ValueError("out of order or out of range edit")
        out.extend(src[pos:start])
        pos = start
        if op == b"d":
            pos += count
            if pos > len(src):
                raise ValueError("deletion past end")
        else:
            for _ in range(count):
                added = patch.readline()
                if not added:
                    raise ValueError("incomplete addition")
                out.append(added)
    return b"".join(out + src[pos:])


def local(name):
    path = ROOT / name
    if path.resolve() != path:
        raise ValueError(f"refusing symlink: {name}")
    return path


def prepare(entries, files):
    pending = {}
    for name, (sha, source) in entries.items():
        data = original(files, source, name)
        patch = EDITS / (name + ".diff")
        if patch.exists():
            data = apply(data, patch.read_bytes())
        if digest(data) != sha:
            raise ValueError(f"unexpected result for {name}")
        path = local(name)
        if not path.exists():
            pending[path] = data
        elif path.read_bytes() != data:
            raise ValueError(f"preserving changed file {name}. Export edits or move it aside and retry")
    for path, data in pending.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as dest:
            dest.write(data)
    print(f"Prepared {len(pending)} files, verified {len(entries)} from {PIN[:8]}")


def export(entries, files, name):
    if name not in entries or name.startswith("analysis/"):
        raise ValueError("select one imported source path from upstream/sources.txt")
    _, source = entries[name]
    old = original(files, source, name)
    new = local(name).read_bytes()
    new.decode("utf-8")
    if not new or b"\0" in new:
        raise ValueError("expected non-empty text")
    diff = subprocess.run(["diff", "-n", "-", ROOT / name], input=old, stdout=subprocess.PIPE)
    if diff.returncode not in (0, 1) or apply(old, diff.stdout) != new:
        raise ValueError("diff -n did not reproduce the edit")
    path = local("upstream/edits/" + name + ".diff")
    if diff.stdout:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(diff.stdout)
    else:
        path.unlink(missing_ok=True)
    entries[name] = digest(new), source
    LOCK.write_text("".join(f"{h} {p}" + (f" {s}" if p != s else "") + "\n"
                            for p, (h, s) in entries.items()))
    print(f"Review upstream/sources.txt and {path.relative_to(ROOT)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "check", "export"])
    parser.add_argument("path", nargs="?", help="repository-relative imported path for export")
    parser.add_argument("--from-repo", type=Path, help="local Git repository containing the pinned commit")
    args = parser.parse_args()
    if bool(args.path) != (args.command == "export"):
        parser.error("only export takes one file path")
    entries = manifest()
    if args.command == "check":
        for name, (sha, _) in entries.items():
            path = local(name)
            if not path.is_file() or digest(path.read_bytes()) != sha:
                raise ValueError(f"missing or changed {name}. See upstream/README.md")
        print(f"Verified {len(entries)} local source files")
        return
    with tempfile.TemporaryDirectory() as temp:
        repo = args.from_repo or Path(temp)
        if not args.from_repo:
            subprocess.run(["git", "init", "-q", "--bare", repo], check=True)
            subprocess.run(["git", "-C", repo, "fetch", "-q", "--no-tags", "--depth=1", URL, PIN],
                           check=True)
        files = load_base(repo)
        if args.command == "prepare":
            prepare(entries, files)
        else:
            export(entries, files, args.path)


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"base: {error}")
