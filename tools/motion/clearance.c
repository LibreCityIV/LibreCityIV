/* Compare the CE path probe with its unmerged segments. All collision
 * responses come from this fixture. No change to a task, clip or runtime. */
#include "../../runtime/motion/ce_sweep.h"
#include <assert.h>
#include <stdio.h>

uint8_t *g_gta4_mem_base;
uint32_t g_image_delta;
enum { PED = 0x10000, TMP = 0x20000, N = 7 };
static CPU cpu;
static int casts, fail_at, ignore_initial, spherical, round_out;
static IVGetupVec obstacle; /* plane normal or sphere centre */
static double offset;      /* plane displacement or sphere radius */

static double projection(IVGetupVec p, IVGetupVec q) {
    return (double)p.x*q.x + (double)p.y*q.y + (double)p.z*q.z;
}
static IVGetupVec point(uint32_t addr) {
    return (IVGetupVec){rdss(addr), rdss(addr+4), rdss(addr+8)};
}
static double clearance(IVGetupVec a, IVGetupVec b, double radius, double *initial) {
    if (!spherical) {
        *initial = projection(a,obstacle) - offset - radius;
        return fmin(*initial,projection(b,obstacle)-offset-radius);
    }
    const double x=a.x-obstacle.x, y=a.y-obstacle.y, z=a.z-obstacle.z;
    const double dx=b.x-a.x, dy=b.y-a.y, dz=b.z-a.z;
    const double d=dx*dx+dy*dy+dz*dz;
    const double t = d ? fmax(0,fmin(1,-(x*dx+y*dy+z*dz)/d)) : 0;
    *initial = sqrt(x*x+y*y+z*z)-radius-offset;
    return hypot(hypot(x+t*dx,y+t*dy),z+t*dz)-radius-offset;
}
void L_00E57C10(CPU *c) { c->esp += 4; }
void L_013E35E0(CPU *c) {
    assert(rd32(c->esp+16)==PED && rd32(c->esp+24)==0x8e);
    const IVGetupVec a=point(rd32(c->esp+4)), b=point(rd32(c->esp+8));
    double start;
    float r=rdss(c->esp+12);
    // Only the left shoulder moves in this fixture. Perturb the *widened*
    // casts by one float step to isolate boundary-rounding disagreements.
    if (round_out && r > .10f) r=nextafterf(r,INFINITY);
    const double gap=clearance(a,b,r,&start);
    c->eax = ++casts == fail_at ? 2 : gap < 0 && !(ignore_initial && start < 0);
    c->esp += 4;
}

static int segmented(const CEPose *path, unsigned n) {
    for (unsigned i=1; i<n; ++i) {
        int ok = gta4_ce_sweep(&cpu,TMP,PED,path+i-1,2,0);
        if (ok!=1) return ok;
    }
    return 1;
}

// A host-only hypothesis. A non-hit on the wider shape is conclusive only
// when the query reports overlaps at the start of its travel.
static int review(const CEPose *path, unsigned n) {
    int broad = gta4_ce_sweep(&cpu,TMP,PED,path,n,0);
    return broad==0 && n>2 ? segmented(path,n) : broad;
}

static void setup(CEPose *p) {
    for (int i=0; i<N; ++i)
        for (int k=0; k<CE_POSE_COUNT; ++k)
            p[i].points[k]=(IVGetupVec){.5f,.5f,1};
}

static void boundaries(CEPose *path) {
    obstacle=(IVGetupVec){1,0,0};
    for (int i=0; i<3; ++i)
        path[i].points[CE_POSE_L_SHOULDER]=(IVGetupVec){.11f,0,1+i*.1f};
    path[1].points[CE_POSE_L_SHOULDER].x=.125f;
    assert(gta4_ce_sweep(&cpu,TMP,PED,path,3,0)==0);
    assert(review(path,3)==1);
    for (int i=1; i<=3; ++i) {
        casts=0; fail_at=i;
        assert(review(path,3)==-1 && casts==i);
    }
    fail_at=0;
    path[1].points[CE_POSE_L_SHOULDER].x=.095f;
    assert(review(path,3)==0);
    // Disabling overlap hits can hide a real inward move: at the start
    // r=.115 overlaps, r=.10 does not. This is a hypothetical engine policy.
    ignore_initial=1;
    assert(review(path,3)==1 && segmented(path,3)==0);
    ignore_initial=0;
    path[0].points[CE_POSE_L_SHOULDER].x=NAN;
    casts=0;
    assert(review(path,3)==-1 && !casts);
    puts("boundary: preserved unknowns, initial-overlap counterexample reproduced");
}

static void cases(CEPose *path, int omit, int rounded) {
    int n=0, widened_only=0, missed=0, broad_calls=0, direct_calls=0, extra_calls=0;
    int hits=0, away_from_tangent=0;
    ignore_initial=omit;
    round_out=rounded;
    for (int angle=0; angle<180; angle+=9) {
        double phi=angle*.017453292519943295;
        const double c=cos(phi),s=sin(phi);
        for (int bend=-23; bend<=23; bend+=2) {
            for (int gap=-13; gap<=27; gap+=2) {
                obstacle=(IVGetupVec){c,s,0};
                offset=0;
                if (spherical) {
                    offset=.035;
                    obstacle=(IVGetupVec){-.035*c,-.035*s,1.15};
                }
                for (int i=0; i<N; ++i) {
                    // Shoulder moves upwards, towards or away from the obstacle.
                    double r=.1+.001*(gap+bend*i*(N-1-i)/9.);
                    path[i].points[CE_POSE_L_SHOULDER]=(IVGetupVec){r*c,r*s,1+.05*i};
                }
                ++n;
                casts=0;
                int broad=gta4_ce_sweep(&cpu,TMP,PED,path,N,0);
                broad_calls+=casts;
                casts=0;
                int direct=segmented(path,N);
                direct_calls+=casts;
                extra_calls+=broad==0 ? casts : 0;
                assert(broad>=0 && direct>=0);
                hits+=direct==0;
                widened_only+=broad==0 && direct==1;
                missed+=broad==1 && direct==0;
                if (broad && !direct && gap!=-bend) ++away_from_tangent;
                if (!omit && rounded) assert(review(path,N)==direct);
            }
        }
    }
    if (!omit) {
        assert(widened_only && !away_from_tangent);
        if (rounded) assert(!missed);
    } else if (!spherical) {
        assert(away_from_tangent>0);
    }
    printf("%s initial=%s ulp=%d cases=%d direct_hits=%d widened_only=%d missed=%d "
           "missed_non_tangent=%d "
           "broad_casts=%d direct_casts=%d review_casts=%d\n",
           spherical?"sphere":"wall",omit?"skip":"hit",rounded,n,hits,widened_only,missed,
           away_from_tangent,
           broad_calls,direct_calls,broad_calls+extra_calls);
}

int main(void) {
    g_gta4_mem_base=calloc(1,0x1d00000);
    assert(g_gta4_mem_base);
    wr32(0x01C49C78,1); wr32(PED+0x28,3<<6); wr32(PED+0x7b0,1);
    CEPose path[N]={0};
    setup(path);
    boundaries(path);
    for (spherical=0; spherical<2; ++spherical) {
        cases(path,0,0);
        cases(path,0,1);
        cases(path,1,1);
    }
    free(g_gta4_mem_base);
}
