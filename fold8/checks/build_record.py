"""Canonical, checksummed JSON records for local builds."""
import hashlib
import json
from pathlib import Path
import re
import tempfile


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def is_digest(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def hashes(root, names):
    return {name: digest(root / name) for name in sorted(names)}


def encode(fields):
    return (json.dumps(fields, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("ascii")


def identity(fields):
    return hashlib.sha256(encode(fields)).hexdigest()


def seal(**fields):
    return dict(fields, record_sha256=identity(fields))


def validate(info, schema, keys):
    if (not isinstance(info, dict) or info.get("schema") != schema
            or info.keys() != {*keys, "schema", "record_sha256"}):
        raise ValueError(f"invalid {schema} fields")
    if info["record_sha256"] != identity({k: v for k, v in info.items() if k != "record_sha256"}):
        raise ValueError(f"{schema} record changed")


def read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"missing or indirect build record: {path.name}")
    raw = path.read_bytes()
    info = json.loads(raw)
    if not isinstance(info, dict) or ("schema" in info and raw != encode(info)):
        raise ValueError(f"invalid build record: {path.name}")
    return info


def publish(path, data):
    """Publish only closed, complete files in a new build directory."""
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / path.name
        staged.write_bytes(data)
        path.hardlink_to(staged)
