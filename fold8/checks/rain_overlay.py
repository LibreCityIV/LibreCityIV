"""Print a diagnostic-only diff. A fresh process without fold-rain is the control."""
import argparse
import difflib
from pathlib import Path
import sys

HEADER = Path("runtime/win32/fold8_teleport.h")
VERIFY = '    if (verify) return distance2 < 1.4f * 1.4f ? NULL : "off-target";'
RAIN = r'''    if (verify) {
        if (!(distance2 < 1.4f * 1.4f)) return "off-target";
        /* Private, single-use, empty marker. No address or value from disk.
         * FORCE_WEATHER_NOW (63737D31), IV rain = 4, until process exit. */
        const char *name = "fold-rain";
        struct stat st;
        if (fstatat(fold_trip.dir, name, &st, AT_SYMLINK_NOFOLLOW))
            return errno == ENOENT ? NULL : "rain-stat";
        if (!S_ISREG(st.st_mode) || st.st_uid != getuid() || st.st_nlink != 1 ||
            st.st_size || unlinkat(fold_trip.dir, name, 0)) return "rain-marker";
        int ok = gta4_dispatch_lookup(fold_trip_va[FT_RAIN]) != NULL;
        if (ok) {
            wr32(args, 4);
            ok = fold_trip_call(c, ctx, FT_RAIN, 1);
        }
        gta4_fold_action("rain", 4, ok ? 1 : 2);
        fprintf(stderr, "[FoldRain] FORCE_WEATHER_NOW(4) dispatch=%s\n", ok ? "ok" : "failed");
        return ok ? NULL : "rain-call";
    }'''


METRICS = r'''/* Read-only CE diagnostics. L_00FB8A60 registers vel at +0x40.
 * L_015B60F0 loads rain/storm, L_015B6E9C selects the working emitter,
 * L_015B5D75..85 copies its Z component. This is not a GPU velocity. */
static void fold_rain_metrics(void) {
    static const uint32_t delays[] = {0, 4, 30, 90, 180, 300};
    if (!fold_trip.rain_next || fold_trip.rain_next > sizeof(delays)/sizeof(delays[0])) return;
    uint32_t frame = gta4_d3d9_get_frame_count();
    uint32_t delta = frame - fold_trip.rain_start;
    if (delta < delays[fold_trip.rain_next - 1]) return;
    do { ++fold_trip.rain_next; }
    while (fold_trip.rain_next <= sizeof(delays)/sizeof(delays[0]) &&
           delta >= delays[fold_trip.rain_next - 1]);
    const uint32_t rain = GVA(0x020586E0u), storm = GVA(0x020587B0u);
    const uint32_t working = GVA(0x02058E90u), weather = GVA(0x01C6DE80u);
    if (!fold_trip_readable(rain, 0x5c) || !fold_trip_readable(storm, 0x4c) ||
        !fold_trip_readable(working, 0x4c) || !fold_trip_readable(weather, 0x1c)) {
        fprintf(stderr, "[FoldRainMetrics] frame=%u unavailable\n", frame);
        return;
    }
    fprintf(stderr, "[FoldRainMetrics] frame=%u delta=%u prev=%u new=%u forced=%u "
            "wetness=%.7g lifeX=%.7g rangeZ=%.7g rainZ=%.7g stormZ=%.7g workingZ=%.7g\n",
            frame, delta, rd32(weather), rd32(weather+4), rd32(weather+8), rdf32(weather+0x18),
            rdf32(rain+0x30), rdf32(rain+0x58), rdf32(rain+0x48), rdf32(storm+0x48),
            rdf32(working+0x48));
}

'''


def overlay(src, metrics=False):
    # Keep the optional entry outside the normal seven-handler check.
    changes = [
        ("#include <fcntl.h>", "#include <errno.h>\n#include <fcntl.h>"),
        ("FT_CAMERA, FT_COUNT\n", "FT_CAMERA, FT_COUNT, FT_RAIN = FT_COUNT\n"),
        ("fold_trip_va[FT_COUNT] = {", "fold_trip_va[FT_COUNT + 1] = {"),
        ("0x015172B0u\n};", "0x015172B0u, 0x015242A0u\n};"),
        (VERIFY, RAIN),
    ]
    if metrics:
        finish = '    gta4_fold_action("teleport", fold_trip.handle, why ? 2 : 1);'
        changes.extend([
            ("uint32_t handle, frame;", "uint32_t handle, frame, rain_start, rain_next;"),
            ("static void fold_trip_finish(", METRICS + "static void fold_trip_finish("),
            (finish, finish + """
    if (!why) {
        fold_trip.rain_start = gta4_d3d9_get_frame_count();
        fold_trip.rain_next = 1;
        fold_rain_metrics();
    }"""),
            ("fold_trip.busy || fold_trip.done) return;", """fold_trip.busy) return;
    if (fold_trip.done) {
        fold_rain_metrics();
        return;
    }"""),
        ])
    if '"fold-rain"' in src:
        raise ValueError("use an uninstrumented tree")
    for old, new in changes:
        if src.count(old) != 1:
            raise ValueError(f"review rain anchor: {old.strip()}")
        src = src.replace(old, new)
    return src


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    p.add_argument("--patch", action="store_true", required=True)
    p.add_argument("--metrics", action="store_true", help="also log CE emitter inputs after each successful trip")
    args = p.parse_args()
    try:
        source = (args.root / HEADER).read_text()
        result = overlay(source, args.metrics)
        sys.stdout.writelines(difflib.unified_diff(source.splitlines(True), result.splitlines(True),
                                                   fromfile=f"a/{HEADER}", tofile=f"b/{HEADER}"))
    except (OSError, ValueError) as error:
        p.error(str(error))
