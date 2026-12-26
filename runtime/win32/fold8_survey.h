#pragma once
/* Optional FoldDrive diagnostic. Only query loaded collision, never spawn or
 * move an actor here. A site is a candidate to recheck before a new take. */
struct fold_survey_site {
    float x,y,z,nx,ny; /* floor point, outward horizontal wall normal */
    unsigned material;
};
static struct fold_survey_state {
    unsigned polls, hits, puddles, walls, rays, cells;
    struct fold_survey_site wall, wet;
    float score, wet_distance;
    unsigned seen[8];
    struct fold_survey_site pending;
    unsigned check;
} fold_survey;

static void fold_survey_reset(void) {
    memset(&fold_survey,0,sizeof fold_survey);
}

#if defined(__ANDROID__) || defined(GTA4_MAC_VISUAL) || defined(FOLD_SURVEY_TEST)
void L_010C8880(CPU *c);

/* Same eight arguments as CE 013E4570..458A. Unlike the public vertical
 * helper this also accepts two different XY endpoints. The 32-byte line
 * and 96-byte hit fit entirely below the caller's native context. */
static int survey_ray(struct fold_drive_call *d,
                      float x,float y,float z,float x2,float y2,float z2,
                      struct fold_survey_site *p) {
    if (d->failed) return 0;
    CPU *c=d->cpu;
    uint32_t line=(d->ctx-128u)&~15u, hit=line+32;
    ++fold_survey.rays;
    c->esp=line;
    c->ecx=hit;
    push32(c,0x0165DB4Du);
    L_00E57C10(c);
    if (c->esp!=line) goto failed;
    const float ends[8]={x,y,z,0,x2,y2,z2,0};
    memcpy(GTA4_PTR(line),ends,sizeof ends);
    c->ecx=rd32(GVA(0x01C49C78u));
    if (!c->ecx) return 0;
    push32(c,0); push32(c,1); push32(c,7); push32(c,UINT32_MAX);
    push32(c,6); push32(c,0); push32(c,hit); push32(c,line);
    push32(c,0x013E458Fu);
    L_010C8880(c);
    if (c->esp!=line) goto failed;
    if (!c->eax) return 0;
    *p=(struct fold_survey_site){rdf32(hit+16),rdf32(hit+20),rdf32(hit+24),0,0,rd8(hit+72)};
    return isfinite(p->x) && isfinite(p->y) && isfinite(p->z) &&
           p->x>=fminf(x,x2)-.03f && p->x<=fmaxf(x,x2)+.03f &&
           p->y>=fminf(y,y2)-.03f && p->y<=fmaxf(y,y2)+.03f &&
           p->z>=fminf(z,z2)-.03f && p->z<=fmaxf(z,z2)+.03f;
failed:
    d->failed=1;
    fold_drive_fail("survey-stack");
    return 0;
}

static void survey_note(const char *kind,const struct fold_survey_site *p) {
    PASS953_LOG("site ms=%u kind=%s x=%.3f y=%.3f z=%.3f nx=%.4f ny=%.4f material=%u",
                pass953.game_ms,kind,p->x,p->y,p->z,p->nx,p->ny,p->material);
}

static void survey_ground(struct fold_drive_call *d) {
    struct fold_survey_site p;
    /* Permuting the cells puts samples across the whole block even in a
     * shortened session. 997 and 2401 are coprime. */
    unsigned n=(fold_survey.cells++ * 997u + 1200u)%2401u;
    float x=919.f+((int)(n%49)-24), y=-563.f+((int)(n/49)-24);
    if (!survey_ray(d,x,y,15.8f,x,y,11.8f,&p)) return;
    ++fold_survey.hits;
    unsigned mat=p.material, bit=1u<<(mat%32);
    if (!(fold_survey.seen[mat/32]&bit)) {
        fold_survey.seen[mat/32]|=bit;
        survey_note("ground",&p);
    }
    if (mat!=96 && mat!=97) return; /* open water 98 is not a puddle */
    float dist=hypotf(p.x-919.f,p.y+563.f);
    if (!fold_survey.puddles++ || dist<fold_survey.wet_distance) {
        fold_survey.wet_distance=dist;
        fold_survey.wet=p;
        survey_note("puddle",&p);
    }
}

/* Reconstruct the wall tangent from two independent parallel probes. A
 * post, a low curb or a corner should fail the later planar checks. */
static int survey_find_wall(struct fold_drive_call *d,struct fold_survey_site *site) {
    unsigned i=fold_survey.polls;
    float x=919.f-3.f*(i%4), y=-563.f+3.f*(i%4);
    float angle=2.39996323f*i, dx=cosf(angle), dy=sinf(angle);
    struct fold_survey_site middle,a,b;
    if (!survey_ray(d,x,y,14.4f,x+dx*24,y+dy*24,14.4f,&middle)) return 0;
    float u=middle.x, v=middle.y;
    if (!survey_ray(d,u-2*dx-dy,v-2*dy+dx,14.4f,u+2*dx-dy,v+2*dy+dx,14.4f,&a) ||
        !survey_ray(d,u-2*dx+dy,v-2*dy-dx,14.4f,u+2*dx+dy,v+2*dy-dx,14.4f,&b) ||
        hypotf((a.x+b.x)*.5f-u,(a.y+b.y)*.5f-v)>.05f) return 0;
    float len=hypotf(a.x-b.x,a.y-b.y);
    if (!(len>1.9f && len<4.f)) return 0;
    float nx=(b.y-a.y)/len, ny=(a.x-b.x)/len;
    if (nx*dx+ny*dy>-.5f) return 0;
    x=u+.8f*nx; y=v+.8f*ny;
    if (!survey_ray(d,x,y,15.5f,x,y,12.f,site) ||
        !(site->z>12.1f && site->z<14.2f) || site->material>=96) return 0;
    site->nx=nx; site->ny=ny;
    return 1;
}

/* Probe a second time after other world updates. The two rows on the
 * wall and the floor samples reject moving traffic and uneven ground.
 * A parked object still needs to be excluded by a separate repeat. */
static int survey_check_wall(struct fold_drive_call *d,const struct fold_survey_site *p) {
    float nx=p->nx, ny=p->ny;
    for (int i=-1;i<=1;i++) {
        float x=p->x-.8f*i*ny, y=p->y+.8f*i*nx;
        struct fold_survey_site floor;
        if (!survey_ray(d,x,y,p->z+.45f,x,y,p->z-.15f,&floor) ||
            fabsf(floor.z-p->z)>.04f) return 0;
        for (int j=0;j<2;j++) {
            float z=p->z+(j ? 1.65f : .35f);
            struct fold_survey_site h;
            if (!survey_ray(d,x+nx,y+ny,z,x-nx,y-ny,z,&h) ||
                fabsf((h.x-x)*nx+(h.y-y)*ny+.8f)>.07f) return 0;
        }
    }
    struct fold_survey_site back;
    float x=p->x+nx, y=p->y+ny;
    return survey_ray(d,x,y,p->z+.45f,x,y,p->z-.15f,&back) && fabsf(back.z-p->z)<=.04f;
}

static void fold_survey_step(struct fold_drive_call *d) {
    if (d->failed || !rd32(GVA(0x01C49C78u))) return;
    struct fold_survey_state *s=&fold_survey;
    unsigned first=s->rays, previous=s->cells;
    ++s->polls;
    if (s->check && s->polls>=s->check) {
        struct fold_survey_site p=s->pending;
        s->check=0;
        if (survey_check_wall(d,&p)) {
            float score=hypotf(p.x-919.f,p.y+563.f);
            if (!s->walls++ || score<s->score) {
                s->score=score;
                s->wall=p;
                survey_note("wall",&p);
            }
        }
    }
    if (!s->check && survey_find_wall(d,&s->pending)) s->check=s->polls+8;
    while (!d->failed && s->rays-first<28 && s->cells<2401) survey_ground(d);
    if (s->polls==1 || s->polls%10==0 || (s->cells==2401 && previous<2401))
        PASS953_LOG("survey ms=%u polls=%u rays=%u cells=%u hits=%u puddles=%u walls=%u",
                    pass953.game_ms,s->polls,s->rays,s->cells,s->hits,s->puddles,s->walls);
}
#else
/* The Mac FoldDrive fixture only models vertical road queries. */
static void fold_survey_step(struct fold_drive_call *d) { (void)d; }
#endif
