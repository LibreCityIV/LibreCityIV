"""Diagnostic CE stop queries. Apply to a disposable rain_overlay --metrics tree."""
import argparse
import difflib
from pathlib import Path
import sys

from rain_overlay import HEADER, METRICS


OBSERVER = r'''/* CE IS_CHAR_PLAYING_ANIM (673E4CD2), without calling any guest code.
 * L_01352710 finds move_player in the dictionary pool. L_00DE1C20
 * binary-searches parallel hash/pointer arrays, then the parent dictionary.
 * L_014E5BE0 compares resolved pointers, never motion table slot numbers.
 * Bits 0..5: WStop_L/R, RStop_L/R, SStop_L/R. Missing keys stay unknown. */
static const uint32_t fm_hashes[] = {
    0xc8fa2b73, 0x3fe3193f, 0xe53db8e9, 0x3fc66df9, 0x983aee8c, 0xffb9bd9c
};

static int fm_valid(uint32_t p, uint32_t size) {
    return !(p & 3) && p <= UINT32_MAX - size && fold_trip_readable(p, size);
}

static uint32_t fm_dictionary(void) {
    uint32_t pool = rd32(GVA(0x0206D5D0u));
    if (!fm_valid(pool, 16)) return 0;
    uint32_t base = rd32(pool), tags = rd32(pool+4);
    uint32_t n = rd32(pool+8), stride = rd32(pool+12);
    if (!n || n > 16384 || stride < 12 || stride > 4096 || (stride & 3) ||
        !fm_valid(base, n*stride) || !fm_valid(tags, n)) return 0;
    for (uint32_t i=0; i<n; ++i) {
        uint32_t entry = base + i*stride;
        if (!(rd8(tags+i) & 0x80) && rd32(entry+8) == 0x319f9352u) return rd32(entry);
    }
    return 0;
}

static int fm_query(unsigned *known, unsigned *playing) {
    uint32_t id = rd32(GVA(0x019C6F14u)), expected, info = fold_trip_player(id);
    if (!info || !fold_trip_ped(id, &expected) || expected != fold_trip.handle ||
        (expected & 0x80)) return 0;
    uint32_t ped = rd32(info + 0x598);
    if (!fm_valid(ped, 0xb34) || (rd8(ped+0x26c) & 4)) return 0;
    uint32_t controller = rd32(ped+0x78);
    if (!fm_valid(controller, 0x1a2c)) return 0;
    uint32_t clips[6] = {0}, dict = fm_dictionary();
    *known = *playing = 0;
    for (unsigned depth=0; dict && *known != 63; ++depth) {
        if (depth >= 8 || !fm_valid(dict, 0x1c)) return 0;
        uint32_t n = rd16(dict+0x14), hashes = rd32(dict+0x10), values = rd32(dict+0x18);
        if (n && (!fm_valid(hashes, 4*n) || !fm_valid(values, 4*n))) return 0;
        for (unsigned i=0; i<6; ++i) {
            if (clips[i]) continue;
            uint32_t lo=0, hi=n;
            while (lo < hi) {
                uint32_t mid = (lo+hi)/2, key = rd32(hashes+4*mid);
                if (key < fm_hashes[i]) lo = mid+1;
                else hi = mid;
            }
            if (lo < n && rd32(hashes+4*lo) == fm_hashes[i]) {
                clips[i] = rd32(values+4*lo);
                if (!fm_valid(clips[i], 4)) return 0;
                *known |= 1u << i;
            }
        }
        dict = rd32(dict+8);
    }
    if (!*known) return 0;
    uint32_t node = rd32(controller+0x1a28);
    for (unsigned depth=0; node; ++depth) {
        if (depth >= 64 || !fm_valid(node, 0x90)) return 0;
        if (rd16(node+0x48) == 1) {
            uint32_t clip = rd32(node+0x44);
            for (unsigned i=0; i<6; ++i)
                if (clip && clip == clips[i]) *playing |= 1u << i;
        }
        node = rd32(node+0x8c);
    }
    return 1;
}

static void fold_motion_metrics(void) {
    if (!fold_trip.rain_next || fold_trip.motion_next > 600) return;
    uint32_t frame = gta4_d3d9_get_frame_count(), delta = frame - fold_trip.rain_start;
    if (delta < fold_trip.motion_next) return;
    if (delta > 600) { fold_trip.motion_next = 601; return; }
    unsigned known, playing;
    if (!fm_query(&known, &playing)) known = playing = 0;
    unsigned state = (known << 6) | playing;
    if (!fold_trip.motion_next || state != fold_trip.motion_state ||
        delta != fold_trip.motion_next || !(delta % 60))
        fprintf(stderr, "[FoldMotion] frame=%u delta=%u known=%02x playing=%02x samples=%u\n",
                frame, delta, known, playing, fold_trip.motion_samples + 1);
    ++fold_trip.motion_samples;
    fold_trip.motion_next = delta + 1;
    fold_trip.motion_state = state;
}

'''


def overlay(src):
    fields = 'uint32_t handle, frame, rain_start, rain_next;'
    tick = '        fold_rain_metrics();'
    if src.count(METRICS) != 1 or src.count(tick) != 2 or src.count(fields) != 1 or 'fm_query' in src:
        raise ValueError("apply rain_overlay --metrics first, review unknown or duplicate anchors")
    return (src.replace(fields, fields + '\n    uint32_t motion_next, motion_state, motion_samples;')
            .replace(METRICS, OBSERVER + METRICS)
            .replace(tick, tick + '\n        fold_motion_metrics();'))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--patch", action="store_true", required=True)
    args = p.parse_args()
    try:
        src = (args.root / HEADER).read_text()
        sys.stdout.writelines(difflib.unified_diff(src.splitlines(True), overlay(src).splitlines(True),
                                                   fromfile=f"a/{HEADER}", tofile=f"b/{HEADER}"))
    except (OSError, ValueError) as error:
        p.error(str(error))
