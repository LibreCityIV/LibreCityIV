"""Plan IV cases, review the 953 archive and stage the stationary pilot offline. No USB or launch."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

import ce
import motion_handoff
import playground as pg
from visual_assets import checked_path

PILOT = pg.ROOT / "fold8/playground/stationary.json"
# Triggers describe stock inputs. They must be observable even in an all-off run.
CASES = {
    "gusts": dict(marker="iv-rain-gusts", trigger="fresh rain copy, phase = game_ms % 65536",
                  observe="unchanged XYZ, terrain collisions, spatial noise and peak shader",
                  control="same phase with original XY",
                  needs=["emitter_xy", "game_ms", "main_view"]),
    "drying": dict(marker="iv-wet-reflections", trigger="wetness falls through 0.1 after rain",
                   observe="ReflectionParams.y, masked pass, road luminance vs game_ms",
                   control="dry start, missing mask",
                   needs=["rain_to_clear", "wetness_series", "pass_and_mask", "main_view"]),
    "step": dict(marker="iv-contact-ripples", trigger="target foot on material 96 or 97",
                 observe="contact point, wave count, edge, expiry at 680 ms",
                 control="dry curb, open water 98",
                 needs=["puddle_location", "walk_to_contact", "foot_and_surface", "wave_draw"]),
    "wheel": dict(marker="iv-contact-ripples", trigger="target wheel wet FX in road segment",
                  observe="wheel identity, duplicate events, wave count, expiry at 460 ms",
                  control="same wheel twice in one tick, dry road",
                  needs=["wet_drive", "wheel_and_segment", "wave_draw"]),
    "getup": dict(marker="iv-obstacle-getup", trigger="ordinary BlendFromNM, stock path blocked",
                  observe="stock and selected clips, shoulder clearance, control return",
                  control="open ground, no valid alternative, forced clip",
                  needs=["wall_location", "fall", "pose_and_candidates", "control_return"]),
}
# Public IV identifiers. Sources and limits in fold8/evidence/engine-bench.md.
NATIVES = {
    "GET_GAME_CAM": 0x0B2A2801, "GET_ROOT_CAM": 0x75E005F1,
    "GET_CAM_POS": 0x60C22E93, "GET_CAM_ROT": 0x51A06698, "GET_CAM_FOV": 0x7BF4652D,
    "GET_CHAR_HEADING": 0x057A3AC7, "GET_TIME_OF_DAY": 0x384B3876,
    "GET_GAME_TIMER": 0x022B2DA9, "GET_CURRENT_WEATHER": 0x27E421EA,
    "TASK_GO_STRAIGHT_TO_COORD": 0x19591255,
    "SWITCH_PED_TO_RAGDOLL_WITH_FALL": 0x13E4042D, "IS_CHAR_GETTING_UP": 0x4A906237,
}


def registrations(root):
    with checked_path(root, Path("GTAIV.exe")).open("rb") as src:
        data = src.read(ce.CE_SIZE + 1)
    pg.require(hashlib.sha256(data).hexdigest() == ce.CE_SHA256, "expected original CE")
    import pefile
    pe = pefile.PE(data=data, fast_load=True)
    section, = [s for s in pe.sections if s.Name.rstrip(b"\0") == b".text"]
    code = section.get_data()
    return {name: "%08X" % motion_handoff.registration(
        code, section.VirtualAddress, pe.OPTIONAL_HEADER.ImageBase, native)
        for name, native in NATIVES.items()}


def plan():
    # Preserve descriptors for replaying historical evidence.
    archived = {"drying", "wheel", "getup"}
    markers = sorted({c["marker"] for k, c in CASES.items() if k not in archived})
    android = pg.ROOT / "android/app/src/main"
    menu = (android / "java/com/gta4recomp/MainActivity.kt").read_text()
    jni = (android / "cpp/jni_bridge.cpp").read_text()
    pg.require(sorted(re.findall(r'makeEngineCheck\(\s*"[^"]+",\s*"([^"]+)"\s*\)', menu)) ==
               sorted(re.findall(r'iv_enabled\(\s*"([^"]+)"\s*\)', jni)) == markers,
               "review engine feature coverage")
    return dict(campaign="iv", cases=CASES, archived=sorted(archived), markers=markers, order=["A0", "A1", "B", "A2"],
                pilot="gusts", scope="setup_only", acceptance="unmeasured")


def stage(out):
    """One stock scene, fresh process per pass. The caller owns all private settings."""
    catalog = plan()
    spec = pg.read(PILOT)
    pg.require(spec["variant"] == "original" and spec["scene"]["weather"] == "rain" and
               all(s["op"] in ("wait", "capture") for s in spec["steps"]), "review pilot")
    manifest = pg.stage(spec, out)
    series = []
    for label in catalog["order"]:
        enabled = [CASES[catalog["pilot"]]["marker"]] if label == "B" else []
        folder = out / label
        folder.mkdir(mode=0o700)
        for marker in enabled:
            (folder / marker).touch(mode=0o600, exist_ok=False)
        series.append(dict(label=label, playground_arm="A", present=enabled,
                           absent=[m for m in catalog["markers"] if m not in enabled]))
    report = dict(scenario_sha256=manifest["sha256"], case=catalog["pilot"],
                  scope=catalog["scope"], series=series)
    (out / "bench.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan").add_argument("--ce", type=Path, help="check IV registrations in original CE")
    sub.add_parser("stage").add_argument("--out", type=Path, required=True, help="new temporary directory")
    review = sub.add_parser("review", help="plan event windows and review the original Fold8 takes")
    review.add_argument("--case", choices=CASES)
    review.add_argument("--html", type=Path, help="new offline report outside the clone")
    args = parser.parse_args()
    try:
        if args.cmd == "stage":
            result = stage(args.out)
        elif args.cmd == "review":
            import bench_review
            result = bench_review.review(plan(), args.case)
            if args.html:
                bench_review.gallery(result, args.html)
        else:
            result = plan()
            if args.ce:
                result.update(ce_sha256=ce.CE_SHA256, registration_rva=registrations(args.ce))
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except (ImportError, OSError, ValueError, KeyError) as error:
        print(json.dumps(dict(status="invalid", error=str(error))))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
