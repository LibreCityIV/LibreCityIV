"""Private CE diagnostics. Compose on an unmodified fold8_teleport.h."""
import motion_overlay
import rain_overlay


READ = r'''/* PG01 and PGW1..3 use little-endian fields. Never take a handler,
 * guest pointer, destination or argument count from the marker. */
static const char *fold_play_read(void) {
    const int dir = fold_trip.dir;
    struct stat watch, file, current;
    if (fstatat(dir, "fold-watch", &watch, AT_SYMLINK_NOFOLLOW) ||
        !S_ISREG(watch.st_mode) || watch.st_uid != getuid() ||
        watch.st_nlink != 1 || watch.st_size != 0) return NULL;
    const char *name = "fold-play";
    int fd = openat(dir, name, O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if (fd < 0) return errno == ENOENT ? NULL : "play-open";
    uint32_t raw[4];
    int ok = !fstat(fd, &file) && S_ISREG(file.st_mode) && file.st_uid == getuid() &&
             file.st_nlink == 1 && file.st_size == 16 && read(fd, raw, sizeof(raw)) == 16;
    if (close(fd) || !ok) return "play-marker";
    const unsigned char *tag = (const unsigned char *)raw;
    unsigned release = 0;
    if (!memcmp(tag, "PGW", 3) && tag[3] >= '1' && tag[3] <= '3')
        release = tag[3] - '0';
    else if (memcmp(raw, "PG01", 4)) return "play-marker";
    uint32_t weather = raw[1], minutes = raw[2];
    float heading;
    memcpy(&heading, &raw[3], 4);
    /* Check the IEEE exponent explicitly even in finite-math builds. */
    if ((weather != UINT32_MAX && weather != 1 && weather != 4 && weather != 7) ||
        (minutes != UINT32_MAX && minutes >= 1440) ||
        (raw[3] & 0x7f800000u) == 0x7f800000u || !(heading >= 0 && heading < 360))
        return "play-values";
    if ((minutes != UINT32_MAX && !gta4_dispatch_lookup(fold_trip_va[FT_TIME])) ||
        (weather != UINT32_MAX && !gta4_dispatch_lookup(fold_trip_va[FT_RAIN])))
        return "play-handler";
    if (fstatat(dir, name, &current, AT_SYMLINK_NOFOLLOW) ||
        current.st_dev != file.st_dev || current.st_ino != file.st_ino ||
        current.st_nlink != 1 || current.st_size != 16 || current.st_uid != getuid() ||
        unlinkat(dir, name, 0)) return "play-unlink";
    fold_trip.weather = weather;
    fold_trip.minutes = minutes;
    fold_trip.heading = heading;
    fold_trip.release = release;
    fold_trip.play = 1;
    return NULL;
}

'''


VERIFY = r'''    if (verify) {
        if (!(distance2 < 1.4f * 1.4f)) return "off-target";
        if (!fold_trip.play) return NULL;
        /* Same argument order as FoldDrive. Force only requested fields. */
        if (fold_trip.minutes != UINT32_MAX) {
            wr32(args, fold_trip.minutes / 60);
            wr32(args+4, fold_trip.minutes % 60);
            if (!fold_trip_call(c, ctx, FT_TIME, 2)) return "time-call";
        }
        if (fold_trip.weather != UINT32_MAX) {
            wr32(args, fold_trip.weather);
            if (!fold_trip_call(c, ctx, FT_RAIN, 1)) return "weather-call";
        }
        return NULL;
    }'''


def overlay(src):
    if '"fold-play"' in src:
        raise ValueError("use an uninstrumented tree")
    src = motion_overlay.overlay(rain_overlay.overlay(src, metrics=True))
    home = '    if (!(distance2 <= 9.0f)) return "not-at-home";'
    finish = '    gta4_fold_action("teleport", fold_trip.handle, why ? 2 : 1);'
    changes = [
        ("int busy, done, dir;", "int busy, done, dir, play;\n    uint32_t weather, minutes, release;\n    float heading;"),
        ("FT_RAIN = FT_COUNT\n", "FT_RAIN = FT_COUNT, FT_TIME\n"),
        ("fold_trip_va[FT_COUNT + 1]", "fold_trip_va[FT_COUNT + 2]"),
        ("0x015242A0u\n};", "0x015242A0u, 0x01567190u\n};"),
        ("static const char *fold_trip_run(", READ + "static const char *fold_trip_run("),
        (rain_overlay.RAIN, VERIFY),
        (home, home + '\n    const char *why = fold_play_read();\n    if (why) return why;'),
        ("wrf32(args + 4, 87.07727f);", "wrf32(args + 4, fold_trip.play ? fold_trip.heading : 87.07727f);"),
        (finish, finish + r'''
    if (!why && fold_trip.play && fold_trip.release) {
        gta4_fold_action("play.arm", fold_trip.release, 0);
        fprintf(stderr, "[FoldPlayRelease] frames=%u\n", fold_trip.release);
    }
    if (fold_trip.play)
        fprintf(stderr, "[FoldPlay] weather=%u minutes=%u heading=%.9g result=%s\n",
                fold_trip.weather, fold_trip.minutes, fold_trip.heading, why ? why : "ok");'''),
    ]
    for old, new in changes:
        if src.count(old) != 1:
            raise ValueError(f"review playground anchor: {old.strip()}")
        src = src.replace(old, new)
    return src


def trace_overlay(src):
    """All state transitions run under Recorder::mutex. Only Present opens files."""
    from phase_overlay import replace

    src = replace(src, "if (captured || n % 30 == 0) {", "{ /* Playground: publish frame number */")
    src = replace(src, "    Word next = 1,", """    // One arm per successful PGW trip. Zero count means idle or cancelled.
    bool play_mode = false;
    Word play_count = 0, play_down = 0, play_up = 0;
    uint64_t play_deadline = 0;
    Word next = 1,""")
    src = replace(src, "        remaining = inputs = 0;", """        remaining = inputs = 0;
        play_mode = false;
        play_count = play_down = play_up = 0;""")
    src = replace(src, "        append(op, 0, {a, b});", """        append(op, 0, {a, b});
        if (!std::strcmp(op, "play.arm")) {
            play_count = !play_mode && !commands && !remaining && a >= 1 && a <= 3 && !b ? a : 0;
            play_mode = true;
            play_deadline = now() + UINT64_C(30000000000);
        } else if (play_count && a == 17 && !std::strcmp(op, "input.key")) {
            if (b == 1 && !play_down) play_down = next;
            else if (!b && play_down && next > play_down && !play_up) play_up = next;
            else play_count = 0;
        }""")
    src = replace(src, "        next = n + 1;\n        arm();", """        if (play_mode && captured && std::strcmp(status, "ok")) remaining = 0;
        if (play_count) {
            if (n != next || !called || hr || now() >= play_deadline) play_count = 0;
            else if (play_up == n) {
                remaining = play_count;
                play_count = 0;
            }
        }
        next = n + 1;
        // PGW never consumes the manual fold-capture file.
        if (!play_mode || remaining) arm();""")
    return src
