/* Mac-only synthetic CE calls. Compare all guest bytes with a direct run. */
#include <assert.h>
#include <unistd.h>
#include "../../host_pc/visual/visibility.c"

enum { ENTRY = 0x10000, OWNER = 0x10100, STAMP = OWNER+0x3c, SELF = 0x10200,
       ARGS = 0x10300, XYZ = 0x10400, BANK = 0x11000, EFFECT = 0x1f000 };
enum Case { NONE, EMPTY, MIXED, SINGLE, PAIR, TRIPLE, PAD, BAD_ENTRY, BAD_CALL, BAD_STACK,
            BAD_OWNER, BAD_SELF, BAD_BANK, BAD_MATRIX, DURING, AFTER,
            RECURSE, CROSS, OTHER_CPU, UNSCOPED };
static enum Case mode;
static unsigned difference;
static bool wrapped;
static struct { CPU cpu, other; uint32_t words[0x20000/4]; } guest, reference;
uint8_t *g_gta4_mem_base = (uint8_t *)guest.words;
#define WORD(a) guest.words[(a)/4]

void __real_L_014934E0(CPU *c) {
    c->eax = c->eax * 7 + ++WORD(EFFECT);
    c->xmm[3].u32[2] ^= c->eax;
    c->esp += 4;
}

void __real_L_01478680(CPU *c) {
    ++c->ebx;
    if (mode == RECURSE && c->ebx == 1)
        (wrapped ? __wrap_L_01478680 : __real_L_01478680)(c);
    unsigned n = mode == NONE ? 0 : mode == TRIPLE ? 3 : mode == SINGLE ? 1 : 2;
    for (unsigned i = 0; i < n; ++i) {
        /* Distinct addresses, bank, selector and padding. Only XYZ match. */
        uint32_t p = XYZ + i*0x100;
        for (unsigned j = 0; j < 24; ++j)
            WORD(p+4*j) = j%4 == 3 ? 100+i : j+1;
        if (mode == TRIPLE && i == 1)
            WORD(p+4*(difference+difference/3)) ^= 1;
        uint32_t args[] = {GVA(0x01493D09u), 70+i, i%2, p, p+16, p+32};
        c->ecx = SELF;
        c->esp = ARGS;
        if (i == 1) {
            if (mode == PAD) WORD(((ARGS-4)&~15u)-0x94) = 42;
            if (mode == BAD_CALL) ++args[0];
            if (mode == BAD_SELF) c->ecx = 0;
            if (mode == BAD_BANK) args[2] = UINT32_MAX;
            if (mode == BAD_MATRIX || mode == EMPTY || mode == MIXED) args[5] = UINT32_MAX-8;
            if (mode == DURING) ++WORD(STAMP);
            if (mode == CROSS && wrapped) visibility_frame(atomic_load(&current)+1);
        }
        memcpy(&WORD(ARGS), args, sizeof args);
        CPU *inner = mode == OTHER_CPU && i ? &guest.other : c;
        (wrapped ? __wrap_L_014934E0 : __real_L_014934E0)(inner);
    }
    if (mode == DURING) --WORD(STAMP); /* restored by exit */
    if (mode == AFTER) ++WORD(STAMP);
    c->eip ^= c->eax;
}

static void execute(bool observe_calls) {
    wrapped = observe_calls;
    memset(&guest, 0, sizeof guest);
    guest.cpu.esp = mode == BAD_STACK ? 0xffff : ENTRY;
    WORD(ENTRY) = mode == SINGLE ? GVA(0x01479559u) : GVA(0x01479386u);
    if (mode == BAD_ENTRY) ++WORD(ENTRY);
    WORD(ENTRY+4) = mode == BAD_OWNER ? UINT32_MAX : OWNER;
    WORD(STAMP) = 123;
    WORD(SELF) = BANK;
    WORD(BANK+0x4000) = mode == EMPTY ? 0 : 1;
    WORD(BANK+0x5580+0x4000) = mode == EMPTY || mode == MIXED ? 0 : 9;
    if (mode == UNSCOPED)
        (wrapped ? __wrap_L_014934E0 : __real_L_014934E0)(&guest.cpu);
    else
        (wrapped ? __wrap_L_01478680 : __real_L_01478680)(&guest.cpu);
}

static void compare(enum Case which) {
    mode = which;
    execute(false);
    memcpy(&reference, &guest, sizeof guest);
    execute(true);
    assert(!active && !memcmp(&reference, &guest, sizeof guest));
}

static void check(enum Case which, Row expected) {
    uint32_t frame = atomic_load(&current)+1;
    visibility_frame(frame);
    compare(which);
    Row *row = &rows[frame];
#define MATCH(k) assert(GET(k) == expected.k);
    COUNTERS(MATCH)
#undef MATCH
}

static void configure(const char *s) {
    assert(!setenv("GTA4_RAGE_STRIDE", s, 1));
    assert(visibility_start());
}

static void sparse(const char *s) {
    configure(s);
    visibility_frame(atomic_load(&current)+1);
    Row *row = &rows[current];
    for (unsigned i = 0; i < 256; ++i) compare(SINGLE);
    assert(GET(outer) == 256 && GET(sampled) > 0 && GET(sampled) < 256);
    assert(GET(one) == GET(sampled) && GET(calls) == GET(one));
}

int main(void) {
    assert(!unsetenv("GTA4_RAGE_STRIDE") && visibility_start());
    check(PAIR, (Row){0});
    assert(!setenv("GTA4_RAGE_STRIDE", "2", 1) && !visibility_start());
    configure("1");
#define SAMPLE(which, ...) check(which, (Row){.outer=1, .sampled=1, __VA_ARGS__})
    SAMPLE(NONE, .zero=1, .entry_zero=1);
    SAMPLE(EMPTY, .empty=2, .zero=1, .entry_multiple=1);
    SAMPLE(MIXED, .empty=1, .one=1, .calls=1, .entry_multiple=1);
    SAMPLE(SINGLE, .one=1, .calls=1, .entry_one=1);
    assert(grids[current][1].one == 1 && grids[current][0].one == 0);
    SAMPLE(PAIR, .multiple=1, .calls=2, .repeats=1, .same=1, .all_same=1, .same_pad=1, .entry_multiple=1);
    assert(grids[current][0].same_pad == 1 && grids[current][1].same_pad == 0);
    SAMPLE(PAD, .multiple=1, .calls=2, .repeats=1, .same=1, .all_same=1, .pad_change=1, .entry_multiple=1);
    for (difference = 0; difference < 18; ++difference)
        SAMPLE(TRIPLE, .multiple=1, .calls=3, .repeats=2, .entry_multiple=1);
    SAMPLE(BAD_ENTRY, .other_entry=1);
    SAMPLE(BAD_CALL, .other_call=1);
    SAMPLE(BAD_STACK, .unreadable=1);
    SAMPLE(BAD_OWNER, .unreadable=1);
    SAMPLE(BAD_SELF, .unreadable=1);
    SAMPLE(BAD_BANK, .unreadable=1);
    SAMPLE(BAD_MATRIX, .unreadable=1);
    SAMPLE(DURING, .changed=1);
    SAMPLE(AFTER, .changed=1);
    SAMPLE(OTHER_CPU, .changed=1);
    SAMPLE(RECURSE, .nested=1);
    SAMPLE(CROSS, .crossed=1);
    assert(!rows[current].calls && !rows[current].outer);
    check(UNSCOPED, (Row){.unscoped=1});
    configure("0");
    check(PAIR, (Row){0});
    check(UNSCOPED, (Row){0});
    sparse("64");
    sparse("16");

    char dir[] = "/tmp/visibility-XXXXXX";
    assert(mkdtemp(dir) && !chdir(dir));
    assert(visibility_finish() && !visibility_finish()); /* never overwrite */
    assert(!unlink("visibility.csv"));
    visibility_frame(atomic_load(&current));
    assert(!visibility_finish());
    assert(!chdir("/") && !rmdir(dir));
    return 0;
}
