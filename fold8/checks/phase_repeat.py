"""Repeat the pinned Mac particle checks without installing or keeping any assets.

Use the same Python environment as phase_source and phase_fog_quality. Exact
reference repeat is stricter than the numerical checks on a different GPU.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from depth import need
import phase_isolate_gpu
import phase_route
import phase_source

HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parent / "evidence"


def repeat(ce, archive, tools, validator):
    subprocess.run([sys.executable, "-B", HERE/"visual_probe.py", "--ce", ce], check=True)
    source = phase_source.check(ce)
    need(json.loads(json.dumps(source)) == json.loads((REFERENCE/"visual-source.json").read_bytes()),
         "CE structure disagrees with reference")
    # Read the large captures only once for both rules and both negative controls.
    rows = phase_route.collect_draws(ce, [], archive)
    for rule, count in (("fog", 4), ("ped_breath", 1)):
        base = phase_route.evaluate(rows, rule, False)
        negative = phase_route.evaluate(rows, rule, True)
        need(base["ok"] and base["target"] == count and base["control"] == 7-count
             and not negative["ok"] and negative["unexpected"] == count,
             f"wrong archive routing for {rule}")
        print(f"{rule}: baseline {count}, control {7-count}, negative rejected")
    fog = subprocess.check_output([sys.executable, "-B", HERE/"phase_fog_quality.py", "--ce", ce])
    need(fog == (REFERENCE/"visual-fog.csv").read_bytes(), "review BC3 midpoint results")
    with tempfile.TemporaryDirectory(prefix="isolated-metal-") as work:
        result = phase_isolate_gpu.run(ce, tools, validator, Path(work))
    need(result == json.loads((REFERENCE/"visual-isolated.json").read_bytes()),
         "numeric checks passed but exact GPU or zlib results differ, compare phase_isolate_gpu.py output")
    print("PASS: CE sites, rule selection controls, BC3 and isolated Metal probes")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("ce", "archive", "tools", "validator"):
        p.add_argument("--"+key, type=Path, required=True)
    args = p.parse_args()
    try:
        repeat(args.ce, args.archive, args.tools, args.validator)
    except (OSError, ValueError, ImportError, subprocess.SubprocessError) as error:
        p.error(str(error))
