"""Reversible, Mac-only instrumentation of an owner's clean technical snapshot."""
import argparse
import fcntl
import os
import shutil
from pathlib import Path
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FIELDS = "phase,ms,frame,game_ms,x,y,z,yaw,packet,lx,ly,outside,passed,failed,stamp"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def edit(text, old, new):
    require(text.count(old) == 1, "unexpected kit source at "+old)
    return text.replace(old, new)


def segment(text, start, end):
    a = text.index(start)
    return text[a:text.index(end, a)]


def changes(original):
    drive = "runtime/win32/fold8_drive.h"
    trip = "runtime/win32/fold8_teleport.h"
    visual = "runtime/win32/fold8_visual.h"
    story = "runtime/win32/fold8_story.h"
    main = "host_pc/visual/main.cpp"
    shim = "runtime/input/dinput8_xinput_shim.c"
    kit = (original/story).read_text()
    witness = (ROOT/story).read_text()
    body = segment(kit, "static uint32_t fold_story_status(", "/* Status 1")
    body += segment(kit, "static uint32_t fold_story_count(", '#include "fold8_cab.h"')
    foot = segment(witness, "static const char *fold_story_foot(", "static void fold_story_step(")
    body += edit(foot, '="street 253=2 254=0"', '=s->story==1 ? "street 253=1 254=0" : "street 253=2 254=0"')
    marker = segment(kit, "    struct stat st;", "static void fold_story_press_a(")
    header = kit[:kit.index("enum { STORY_NEAR")]
    header += """static int fold_story_marker(int dir, const char *bytes) {
    int mode=!memcmp(bytes,"foot1",5) ? 1 : !memcmp(bytes,"foot2",5) ? 2 : 0;
""" + marker
    yield story, header + edit((HERE/"observe.h").read_text(),
                               "/* Kit reader and the branch's passive witness are inserted here. */", body)
    source = edit((original/visual).read_text(), 'dir,"fold-pass953"', 'dir,"fold-drive"')
    yield visual, edit(source, "|| st.st_size ||", "|| st.st_size!=5 ||")
    # Refuse the teleport, drive, park and scripted camera paths.
    source = (original/trip).read_text()
    teleport = segment(source, "        if (!S_ISREG(st.st_mode) ||\n            st.st_uid", "    }\n    fold_trip.busy = 1;")
    yield trip, edit(source, teleport, "        close(dir); return;\n")
    source = edit((original/drive).read_text(), "defined(GTA4_TEST_STORY)", "defined(GTA4_MAC_VISUAL)")
    source = edit(source, "return fold_pass953_open(dir, now);", "return 0;")
    source = edit(source, "if (unlinkat(dir, marker, 0))", "if (!story || unlinkat(dir, marker, 0))")
    source = edit(source, "OK Roman2 %s", "OK MacFoot %s")
    source = edit(source, "phase,elapsed_ms,frame,x,y,z,control,mission,roman2,cut_ms,lx,ly", FIELDS)
    yield drive, source
    source = edit((original/main).read_text(), "namespace fs =", (HERE/"pad.hpp").read_text()+"\nnamespace fs =")
    source = edit(source, "gta4::GuestHooks hooks{};", "static ExternalPad pad; gta4::GuestHooks hooks{};")
    source = edit(source, "gta4_fold_start(files.c_str());", "pad.start(); gta4_fold_start(files.c_str());")
    source = edit(source, "hooks.draining = []{};", "hooks.draining = []{pad.stop();};")
    yield main, edit(source, "fs::current_path(files);", """fs::current_path(files);
    if (limit!=1 || !fs::is_regular_file("fold-drive")) throw std::runtime_error("expected isolated foot take");""")
    # Only CE's successful XInput read, after writing the guest result.
    mark = "    wr16(pstate + 14u, (uint16_t)st.thumb_ry);"
    yield shim, edit((original/shim).read_text(), mark, mark+r"""
    if (user_idx==0)
        fprintf(stderr,"MacP1 %llu %u %d %d %u\n",clock_gettime_nsec_np(CLOCK_MONOTONIC)/1000000ull,
                st.packet_number,st.thumb_lx,st.thumb_ly,
                !!(st.buttons || st.left_trigger || st.right_trigger || st.thumb_rx || st.thumb_ry));""")


def role_dir(directory):
    d = directory.resolve(strict=True)
    require(d.name in ("scenarios", "core") and d.parent.name == "Technical"
            and (d.parent/"lab").is_file() and (d/"profile.json").is_file(), "expected own technical role")
    return d


def lock(file):
    fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)


def stage(d, restore):
    original = d.parent/"source"
    with (d/".access").open("a+") as access:
        lock(access)
        pending = []
        for name, modified in changes(original):
            dest = d/"src"/name
            require(dest.resolve()==dest and dest.stat().st_nlink==1, "unexpected destination")
            base = (original/name).read_text()
            before, after = (modified, base) if restore else (base, modified)
            require(dest.read_text() in (before, after), "unrelated edit in "+name)
            if dest.read_text() == before:
                pending.append((dest, after))
        for dest, after in pending:
            with tempfile.NamedTemporaryFile(mode="w", dir=dest.parent, delete=False) as f:
                f.write(after)
            shutil.copymode(original/dest.relative_to(d/"src"), f.name)
            os.replace(f.name, dest)
    print("restored" if restore else "prepared", len(pending), "sources")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("role", type=Path)
    cli.add_argument("--restore", action="store_true")
    args = cli.parse_args()
    stage(role_dir(args.role), args.restore)
