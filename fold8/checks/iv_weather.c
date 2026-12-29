/* Link the three original CE functions on Mac. See RECOMP-PLAN.md#wet-street. */
#include "cpu.h"
#include "iv_weather.h"
#include <assert.h>
#include <stdio.h>

void __wrap_L_0147FBF0(CPU *);
void __wrap_L_01456AB0(CPU *);
void __wrap_L_015B5D20(CPU *);
uint8_t *g_gta4_mem_base;
uint32_t g_image_delta;
static CPU cpu;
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

static int wet_pass(void) {
    cpu.eax = 0x12345600;
    push32(&cpu, 0x01463580);
    __wrap_L_01456AB0(&cpu);
    assert((cpu.eax >> 8) == 0x123456 && !rd8(0x01EDE041));
    return R8L(cpu.eax);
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
    free(g_gta4_mem_base);
    puts("IV weather: original CE calls, drying, gusts and fallback passed");
}
