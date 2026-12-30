/* CE START_PTFX / STOP_PTFX, chunks 183, 101, 038, 208 and rage_hash_math.
 * Substitute roof hits, particle allocation and the script owner's list. */
#include "cpu.h"
#include <assert.h>
#include <stdio.h>

uint8_t *g_gta4_mem_base;
uint32_t g_image_delta;
static int starts, stops, registered, rays, side, missing;
static int inside, outside;
static float height, lip=.93f;
static uint32_t handle;
struct fold_drive_call { uint32_t ctx; int failed; };
enum { OBJECT=0x20000, MATRIX=0x23000 };
static struct { uint32_t object,handle; int last_list; struct { uint32_t model; } site; } fold_shelter_seen;
static int lookups;
static uint32_t pass953_object(uint32_t pool, uint32_t key) {
    ++lookups;
    return pool==3 && key==19715 ? OBJECT : 0;
}
static int fold_trip_readable(uint32_t p, uint32_t bytes) {
    return (p==OBJECT && bytes<=0x3c) || (p==MATRIX && bytes<=0x40);
}
struct fold_shelter_hit { float z; };
static int fold_shelter_ray(struct fold_drive_call *d, float x, float y, float z,
                            float ex, float ey, float ez, struct fold_shelter_hit *p) {
    assert(!d->failed && x==ex && y==ey && z==5.8f && ez==5.25f && y==21.25f);
    int inner=x==10+side*(lip-.12f);
    assert(inner || x==10+side*(lip+.04f));
    ++rays;
    p->z=height;
    return inner ? inside : outside;
}
static int gta4_dispatch_lookup(int va) { return va!=missing; }
static uint32_t bits(float f) { uint32_t u; memcpy(&u,&f,4); return u; }
static uint32_t call(uint32_t ctx, int va, const uint32_t *args, unsigned count);
#define GTA4_MAC_CITY 1
#define FD_F(f) bits(f)
#define FD(key,...) call(d->ctx,FD_##key,(uint32_t[]){__VA_ARGS__},sizeof((uint32_t[]){__VA_ARGS__})/4)
#include "iv_shelter_drips.h"

void L_01564350(CPU *);
void L_015644A0(CPU *);
static uint32_t call(uint32_t ctx, int va, const uint32_t *args, unsigned count) {
    static CPU cpu;
    assert((va==0x01564350 && count==8) || (va==0x015644A0 && count==1));
    memset(GTA4_PTR(ctx),0,96);
    wr32(ctx,ctx+16); wr32(ctx+4,count); wr32(ctx+8,ctx+32);
    memcpy(GTA4_PTR(ctx+32),args,count*4);
    cpu.esp=ctx;
    push32(&cpu,ctx); push32(&cpu,0);
    (count==8 ? L_01564350 : L_015644A0)(&cpu);
    assert(cpu.esp==ctx-4);
    return rd32(ctx+16);
}
void L_01430B90(CPU *c) {
    uint32_t sp=c->esp,p=rd32(sp+12),r=rd32(sp+16);
    assert(rd32(sp+4)==0x35f1dfd1 && !rd32(sp+8)); /* ambient_water_drips */
    assert(rdf32(p)==10+side*lip && rdf32(p+4)==21.25f && rdf32(p+8)==5.5f-.06f);
    assert(!rdf32(r) && !rdf32(r+4) && !rdf32(r+8));
    assert(rdf32(sp+24)==(lip==.75f ? 2.f : 1.f));
    ++starts; c->eax=handle; c->esp+=28;
}
void L_01430D10(CPU *c) {
    assert(handle && rd32(c->esp+4)==handle);
    ++stops; c->esp+=8;
}
void L_012DB860(CPU *c) { c->eax=7; c->esp+=4; }
static void owner(CPU *c) {
    assert(handle && rd32(c->esp+4)==handle && rd32(c->esp+8)==5 && rd32(c->esp+12)==7);
}
void L_013996D0(CPU *c) { owner(c); ++registered; c->esp+=24; }
void L_0139B1E0(CPU *c) { owner(c); --registered; c->esp+=20; }

static void walk(struct fold_drive_call *d) {
    wr32(0x01FC2C60,3);
    wr32(OBJECT+0x20,MATRIX);
    wrf32(MATRIX+0x30,10); wrf32(MATRIX+0x34,20); wrf32(MATRIX+0x38,3);
    enum { EXIT, LOST, MISSION, DRY, REPLACED, DUKES, UNLOADED, STALE, ROTATED, OTHER };
    for (int end=EXIT;end<=OTHER;++end) {
        /* bm_busstop5 in Dukes is only .728 m from centre to lip.
         * The manhat08 inside ray at .81 m already misses that roof. */
        lip=end==DUKES ? .75f : .93f;
        fold_shelter_seen.site.model=end==DUKES ? 0x4bca75ef : end==OTHER ? 0x391bd092 : 0xd52508a6;
        starts=stops=rays=lookups=0;
        fold_shelter_seen.last_list=0;
        handle=1;
        wr8(0x01B6923C,0);
        wrf32(0x01C6DE98,1);
        wrf32(MATRIX+0x10,end==ROTATED ? .5f : side);
        fold_shelter_seen.object=0;
        fold_shelter_seen.handle=162833;
        for (int i=0;i<86;++i) gta4_shelter_drips_step(d,side>0);
        assert(!starts && !rays);
        fold_shelter_seen.object=OBJECT;
        fold_shelter_seen.handle=end==STALE ? 19716 : 19715;
        wr32(0x01B035B4,UINT32_MAX-400);
        for (int i=0;i<369;++i) gta4_shelter_drips_step(d,side>0);
        int active=end<STALE;
        assert(starts==active && registered==active && rays==2*active && lookups==1);
        if (end==UNLOADED) {
            /* Outside the footprint fold_shelter_step retains the cached
             * pointer and handle even after the pool no longer resolves it. */
            fold_shelter_seen.last_list=-2;
            for (unsigned i=1;i<=30;++i) {
                wr32(0x01B035B4,UINT32_MAX-400+17*i);
                gta4_shelter_drips_step(d,side>0);
            }
            assert(registered && rays==2);
            wr32(0x01FC2C60,0);
            wr32(0x01B035B4,360);
        }
        if (end==LOST) fold_shelter_seen.object=0;
        if (end==MISSION) wr8(0x01B6923C,1);
        if (end==DRY) wrf32(0x01C6DE98,.2f);
        if (end==REPLACED) ++fold_shelter_seen.handle;
        gta4_shelter_drips_step(d,side>0);
        assert(registered==(end==EXIT || end==DUKES));
        if (end==UNLOADED) assert(lookups==4 && starts==1 && stops==1);
        wr32(0x01FC2C60,3);
        gta4_shelter_drips_release(d);
        assert(!registered && stops==active);
    }
}

int main(void) {
    g_gta4_mem_base=calloc(1,0x2000000);
    assert(g_gta4_mem_base);
    struct fold_drive_call d={0x10000,0};
    for (side=-1;side<=1;side+=2) {
        fold_shelter_seen.site.model=0xd52508a6;
        wrf32(0x01C6DE98,.69f);
        assert(!gta4_shelter_drips_start(&d,10,20,3,side>0));
        wrf32(0x01C6DE98,1);
        wr8(0x01B6923C,1);
        assert(!gta4_shelter_drips_start(&d,10,20,3,side>0));
        wr8(0x01B6923C,0);
        missing=FD_STOP_PTFX;
        assert(!gta4_shelter_drips_start(&d,10,20,3,side>0));
        missing=0;
        assert(!rays);
        /* -2 other body, -1 unavailable, 0 miss, 1 live shelter.
         * Even a plausible height on a different body must not start FX. */
        height=5.5f;
        for (inside=-2;inside<=1;++inside) {
            for (outside=-2;outside<=1;++outside) {
                if (inside==1 && outside==0) continue;
                rays=0;
                assert(!gta4_shelter_drips_start(&d,10,20,3,side>0));
                assert(rays==(inside==1 ? 2 : 1));
            }
        }
        inside=1; outside=0; height=5.3f; rays=0;
        assert(!gta4_shelter_drips_start(&d,10,20,3,side>0) && rays==1);
        assert(!starts);
        height=5.5f; rays=0;
        for (handle=0;handle<=1;++handle) {
            uint32_t fx=gta4_shelter_drips_start(&d,10,20,3,side>0);
            assert(fx==handle && registered==(int)handle);
            gta4_shelter_drips_stop(&d,fx);
            assert(!registered);
        }
        assert(starts==2 && stops==1 && rays==4);
        walk(&d);
        starts=stops=rays=0;
    }
    free(g_gta4_mem_base);
    puts("IV shelter drip handlers passed");
}
