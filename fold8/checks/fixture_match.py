"""Compare two empty Android builds by record, library and uncompressed ZIP member."""
import argparse
import hashlib
from pathlib import Path
import zipfile

import apk
import build_record as record
import native_inputs
from android import require


def fixture(path):
    data = record.read(path)
    require(data["schema"] == 1 and data["tag"] == "fold8-fixture" and data["package"] == apk.APP_ID,
            "Expected the standard empty fixture")
    inputs = data["inputs"]
    require(inputs["fixture"] is True and inputs["archive"] is None and inputs["archive_sha256"] is None
            and inputs["turnip_sha256"] is None and inputs["mode"] == "OFF",
            "Unexpected game or training inputs")
    package = path.parents[2] / "fold8-fixture.apk"
    require(path.name == record.identity(data) + ".json" and path.parent.name == data["apk_sha256"]
            and path.parent.parent.name == "records" and record.digest(package) == data["apk_sha256"],
            "Build record and current fixture APK do not match")
    deps = inputs["dependencies"]
    record.validate(deps, native_inputs.SCHEMA, native_inputs.FIELDS)
    require(deps["variant"] == "game" and deps["builder"] == "android_deps", "Unexpected fixture variant")
    apk.check_payload(package, data["libraries"], data["dex_sha256"], deps["variant"])
    # apksigner can use a separate debug key in each private build directory.
    # Compare every other member, including AndroidManifest.xml and resources.
    signatures = {"META-INF/MANIFEST.MF", "META-INF/FOLD8DEB.SF", "META-INF/FOLD8DEB.RSA"}
    with zipfile.ZipFile(package) as z:
        members = {n: hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist() if n not in signatures}
    require("AndroidManifest.xml" in members and record.digest(package) == data["apk_sha256"],
            "Incomplete or changing fixture")
    return package, {k: v for k, v in data.items() if k not in ("apk_sha256", "certificate_sha256")}, members


def compare(first, second):
    a, left, payload = fixture(first)
    b, right, other = fixture(second)
    require(not a.samefile(b), "Choose two separate fixture packages")
    changed = sorted(k for k in payload.keys() | other.keys() if payload.get(k) != other.get(k))
    require(not changed, f"Fixture payload differs in {', '.join(changed)}")
    require(left == right, "Build inputs or native library records differ")
    return len(payload), record.identity(payload)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("records", type=Path, nargs=2, help="Build record paths printed by apk.py")
    try:
        count, digest = compare(*cli.parse_args().records)
    except (OSError, ValueError, TypeError, IndexError, KeyError, zipfile.BadZipFile) as exc:
        cli.error(f"Cannot verify both fixture records ({type(exc).__name__})")
    print(f"PASS: identical fixture inputs and {count} payload members, SHA-256 of member map {digest}")
