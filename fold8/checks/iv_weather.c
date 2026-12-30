/* Link the three original CE functions on Mac. See RECOMP-PLAN.md#wet-street. */
#include "cpu.h"
#include "iv_weather.h"
#include "iv_weather_assets.h"
#include <assert.h>
#include <stdio.h>

void __wrap_L_0147FBF0(CPU *);
void __wrap_L_01456AB0(CPU *);
void __wrap_L_015B5D20(CPU *);
uint8_t *g_gta4_mem_base;
uint32_t g_image_delta;
static CPU cpu;
static unsigned opens;
static bool pack;
static bool lighting(const char *path, size_t length, uint64_t hash) {
    ++opens;
    assert(!strcmp(path, "common/shaders/win32_30_nv8/deferred_lighting.fxc"));
    if (pack) return length == 111506 && hash == UINT64_C(0xf47d37c7b85ef542);
    return length == 107962 && hash == UINT64_C(0x02ead8b1096d6d5f);
}

static void check_lighting(void) {
    for (int ff = 0; ff < 2; ++ff) {
        pack = ff;
        assert(gta4_weather_lighting_asset(ff, false, GTA4_WET_STOCK, false, lighting));
        assert(!gta4_weather_lighting_asset(ff, true, 3, false, lighting));
        assert(!opens);
        assert(gta4_weather_lighting_asset(ff, true, GTA4_WET_FADE, false, lighting));
        assert(!gta4_weather_lighting_asset(!ff, true, GTA4_WET_FADE, false, lighting));
        assert(gta4_weather_lighting_asset(ff, false, GTA4_WET_FADE, false, lighting) == !ff);
        assert(gta4_weather_lighting_asset(ff, true, GTA4_WET_EXTEND, false, lighting) == !ff);
        assert(gta4_weather_lighting_asset(ff, true, GTA4_WET_STOCK, true, lighting) == !ff);
        assert(gta4_weather_lighting_asset(ff, true, GTA4_WET_FADE, true, lighting) == !ff);
        assert(opens == (ff ? 2 : 6));
        opens = 0;
#if defined(GTA4_MAC_FF512) && defined(GTA4_MAC_VISUAL)
        assert(!gta4_weather_ff_ripple_trial_asset(false, true, GTA4_WET_STOCK, true, lighting));
        assert(!gta4_weather_ff_ripple_trial_asset(true, false, GTA4_WET_STOCK, true, lighting));
        assert(!gta4_weather_ff_ripple_trial_asset(true, true, GTA4_WET_STOCK, false, lighting));
        assert(!gta4_weather_ff_ripple_trial_asset(true, true, GTA4_WET_EXTEND, true, lighting));
        assert(!gta4_weather_ff_ripple_trial_asset(true, true, GTA4_WET_FADE, true, lighting));
        assert(!opens);
        assert(gta4_weather_ff_ripple_trial_asset(true, true, GTA4_WET_STOCK, true, lighting) == pack);
        assert(opens == 1);
        opens = 0;
#endif
    }
}
/* No effect directory in this fixture. A missing shader must be a no-op. */
int gta4_mem_query(uint32_t va, uint32_t *base, uint32_t *size, int *prot) {
    (void)va; (void)base; (void)size; (void)prot;
    return 0;
}

static float reflection(uint32_t ms, float wet) {
    wr32(0x01B035B4, ms);
    wrf32(0x01C6DE98, wet);
    push32(&cpu, 0x0144D6C0);
    __wrap_L_0147FBF0(&cpu);
    float result = *fst(&cpu, 0);
    fpop(&cpu);
    assert(rdf32(0x01C6DE98) == wet && cpu.esp == 0x10000);
    return result;
}

static int directional(uint32_t pc) {
    uint8_t before = rd8(0x01EDE041);
    cpu.eax = 0x12345600;
    push32(&cpu, pc);
    __wrap_L_01456AB0(&cpu);
    assert((cpu.eax >> 8) == 0x123456 && rd8(0x01EDE041) == before);
    return R8L(cpu.eax);
}

static int wet_pass(void) {
    int wet = directional(0x01463580);
    assert(wet == directional(0x0146359B));
    return wet;
}

static float wind(float x, float y, float z, uint32_t pc) {
    uint32_t src = cpu.esp + 0x40, dst = 0x02058E90;
    wrf32(src + 0x40, x);
    wrf32(src + 0x44, y);
    wrf32(src + 0x48, z);
    cpu.ecx = dst;
    push32(&cpu, src);
    push32(&cpu, pc);
    __wrap_L_015B5D20(&cpu);
    assert(cpu.esp == 0x10000 && rdss(src + 0x40) == x && rdss(src + 0x44) == y);
    assert(rdf32(dst + 0x48) == z);
    return hypotf(rdss(dst + 0x40) - x, rdss(dst + 0x44) - y);
}

static float gust(float z, uint32_t pc) {
    return wind(0, 0, z, pc);
}

/* Same 12 s rain-to-clear blend and 8 s of clear sky in every arm.
 * The native wet flag is normally maintained by the lighting update. */
static void clearing(void) {
    float half[3] = {0};
    unsigned extra[3] = {0};
    for (unsigned mode = 0; mode < 3; mode++) {
        gta4_weather_start(mode, 0);
        float last = .5f;
        for (unsigned ms = 0; ms <= 20000; ms += 20) {
            float wet = ms < 12000 ? (12000-ms)/12000.f : 0;
            int native = wet > .1f;
            wr8(0x01EDE041, native);
            float y = reflection(ms, wet);
            assert(y >= wet*.5f && y <= last);
            if (mode == GTA4_WET_STOCK || (mode == GTA4_WET_FADE && !native))
                assert(y == wet*.5f);
            if (mode == GTA4_WET_FADE) assert(last - y < .005f);
            if (ms == 6000) half[mode] = y;
            last = y;
            int pass = wet_pass();
            assert(!native || pass);
            extra[mode] += !native && pass;
        }
    }
    printf("clearing at 6 s: %.4f %.4f %.4f extra wet samples: %u %u %u\n",
           half[0], half[1], half[2], extra[0], extra[1], extra[2]);
    assert(half[1] > half[0] + .1f && half[2] == half[1]);
    assert(!extra[0] && extra[1] > 400 && !extra[2]);
}

/* CE starts with 2000 ms per minute. Compare a weather hour from the
 * first 4 -> 1 blend, not from the earlier FORCE_WEATHER request. */
static float weather_hour(unsigned hz) {
    gta4_weather_start(GTA4_WET_FADE, 0);
    float half = 0, last = .5f, peak = 0;
    unsigned peak_ms = 0;
    for (unsigned i = 0; i <= 120*hz; ++i) {
        unsigned ms = 1000*i/hz;
        unsigned minute = ms/2000, second = ms%2000*60/2000;
        float wet = minute < 60 ? 1.f - (minute + second*(1.f/60))*(1.f/60) : 0.f;
        int native = wet > .1f;
        wr8(0x01EDE041, native);
        float y = reflection(ms, wet);
        assert(y >= wet*.5f && y <= last && wet_pass() == native);
        if (!native) assert(y == wet*.5f);
        if (ms == 60000) half = y;
        if (y - wet*.5f > peak) {
            peak = y - wet*.5f;
            peak_ms = ms;
        }
        last = y;
    }
    printf("clearing at %u Hz peak=%.6f ms=%u\n", hz, peak, peak_ms);
    assert(peak_ms >= 71000 && peak_ms < 73000);
    gta4_weather_start(GTA4_WET_FADE, 0);
    assert(reflection(0, 1) == .5f && reflection(1000/hz, 0) == 0 && !wet_pass());
    return half;
}

/* A preset change can close the wet pass during a storm. A new light
 * shower must not recover a brighter reflection from that old pass. */
static void new_shower(unsigned hz) {
    gta4_weather_start(GTA4_WET_FADE, 0);
    assert(reflection(0, 1) == .5f);
    for (unsigned i = 1; i <= 2*hz; ++i) {
        float wet = i <= hz ? 0 : .4f * (i-hz) / hz;
        wr8(0x01EDE041, wet > .1f);
        assert(reflection(i*1000/hz, wet) == wet*.5f);
        assert(wet_pass() == (wet > .1f));
    }
}

static void rain_grids(void) {
    /* Hold the weather option constant across the two data profiles. */
    gta4_weather_start(0, 1);
    for (unsigned rows = 32; rows <= 128; rows *= 4) {
        wr32(0x02058E80, 128);
        wr32(0x02058E84, rows);
        wr32(0x01B035B4, rows * 100);
        assert(!wind(4.025018f, 8.502787f, -25, 0x015B6EA6));
        assert(rd32(0x02058E80) == 128 && rd32(0x02058E84) == rows);
    }
}

static void measure(void) {
    /* A/B/A with the same full 16-bit phase cycle. Check the original
     * emitter copy on every sample, including overflow and pause. */
    for (unsigned arm = 0; arm < 3; ++arm) {
        int enabled = arm == 1;
        gta4_weather_start(0, enabled);
        for (unsigned ms = 0; ms < 65536; ++ms) {
            wr32(0x01B035B4, ms);
            assert(!wind(4.025018f, 8.502787f, -25, 0x015B6EA6));
        }
        gta4_weather_start(enabled, 0);
        assert(reflection(0, 1) == .5f);
        unsigned off = 0;
        float last = .5f;
        for (unsigned ms=100; ms<=90000; ms+=100) {
            float y=reflection(ms, 0);
            int pass=wet_pass();
            if (!off && !pass) off=ms;
            assert(y>=0 && y<=last && (enabled || y==0) && (!off || !pass));
            if (ms==1000 || ms==5000 || ms==14000 || ms==15000 || ms==30000 || ms==90000)
                printf("dry arm=%u ms=%u y=%.7f pass=%d\n",arm,ms,y,pass);
            last=y;
        }
        assert(off && (enabled ? off>30000 : off==100));
        printf("dry arm=%u first_pass_off_ms=%u\n",arm,off);
    }
    gta4_weather_start(1, 0);
    assert(!reflection(0, 0) && !wet_pass());
    assert(reflection(100, .1f)>0 && !wet_pass());
    /* The stock flag in this fixture is always zero. The hook may take
     * over only on the falling edge at wetness <= .1. */
    assert(reflection(200, 1)==.5f && !wet_pass());
    assert(reflection(300, 0)>0 && wet_pass());
    assert(!reflection(2400, 0) && !wet_pass());
    gta4_weather_start(1, 0);
    assert(reflection(0, 1) == .5f);
    gta4_weather_start(1, 0);
    assert(!reflection(0, 0) && !wet_pass());
}

int main(void) {
    check_lighting();
    g_gta4_mem_base = calloc(1, 0x2100000);
    assert(g_gta4_mem_base);
    cpu.esp = 0x10000;
    wrf32(0x019788E8, 1);
    wrf32(0x019CF998, 0.5f);
    wr32(0x01EDE190, 1); wr32(0x01EDE180, 1); wr32(0x020B0FD0, 1);
    gta4_weather_start(0, 0);
    assert(reflection(0, 1) == 0.5f && reflection(1000, 0) == 0 && !wet_pass());
    assert(!gust(-25, 0x015B6EA6));
    gta4_weather_start(1, 0);
    assert(reflection(0, 1) == 0.5f && !gust(-25, 0x015B6EA6));
    float dim = reflection(1000, 0);
    assert(dim > .45f && dim < 0.5f && wet_pass() && reflection(1000, 0) == dim);
    wr32(0x01EDE180, 0);
    assert(!wet_pass());
    wr32(0x01EDE180, 1);
    for (unsigned ms = 2000; ms <= 90000; ms += 1000) {
        float next = reflection(ms, 0);
        assert(next >= 0 && next <= dim);
        dim = next;
    }
    assert(!wet_pass() && reflection(100, 0) == 0);
    gta4_weather_start(0, 1);
    wr32(0x01B035B4, 2560);
    assert(!gust(-25, 0x015B6EA6) && !gust(-25, 0x015B5F81));
    assert(!gust(-2, 0x015B6EA6) && !gust(-40, 0x015B6EA6));
    gta4_weather_start(1, 1);
    assert(reflection(2560, 1) == 0.5f);
    wr8(0x01B6923C, 1);
    assert(!gust(-25, 0x015B6EA6) && !reflection(3560, 0) && !wet_pass());
    wr8(0x01B6923C, 0);
    measure();
    clearing();
    float slow = weather_hour(30), fast = weather_hour(60);
    printf("clearing at 60 s: IV .25 fade 30 Hz %.6f 60 Hz %.6f\n", slow, fast);
    assert(slow > .30f && slow < .31f && fabsf(slow-fast) < .0001f);
    new_shower(30);
    new_shower(60);
    rain_grids();
    free(g_gta4_mem_base);
    puts("IV weather: original CE calls, drying, gusts and fallback passed");
}
