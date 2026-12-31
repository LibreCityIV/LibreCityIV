#pragma once
/* Separate Lab P1 producer. Only the passive foot2 witness decides whether
 * the apartment, outside walk and neutral street stop count. No task calls. */
static struct {
    unsigned goal;
    uint64_t since;
    int file;
} foot_pilot;

static void fold_walk_reset(void) {
    gta4_walk_reset();
    if (foot_pilot.file) close(foot_pilot.file-1);
    memset(&foot_pilot,0,sizeof foot_pilot);
}

/* Same local steering radii as tools/macos/foot/pilot.py. These are not
 * acceptance radii. Use the current gameplay camera, including on stairs. */
static const char *fold_walk_steer(uint64_t now, const float pos[3], float yaw, float *x, float *y) {
    static const float points[][3]={
        {-.90f,-3.15f,.45f},{-3.80f,-3.95f,.45f},{-4.60f,-4.95f,.50f},
        {-4.05f,-5.70f,.40f},{.95f,-5.72f,.50f},{4.95f,-4.95f,.40f},
        {5.90f,-4.20f,.40f},{6.80f,.15f,.65f},{5.562f,6.805f,.70f}
    };
    float u=pos[0]-892.438f, v=pos[1]+499.805f;
    if (!(hypotf(u,v)<15 && fabsf(yaw)<=360)) return "walk-pose";
    if (!foot_pilot.since) foot_pilot.since=now;
    if (now-foot_pilot.since>=9000) return "walk-stalled";
    while (foot_pilot.goal<sizeof(points)/sizeof(*points)) {
        const float *p=points[foot_pilot.goal];
        float dx=p[0]-u, dy=p[1]-v, distance=hypotf(dx,dy);
        if (distance>p[2]) {
            float a=yaw*.01745329252f, c=cosf(a), sn=sinf(a);
            float k=(foot_pilot.goal<4 ? .76f : .84f)/distance;
            *x=k*(dx*c+dy*sn);
            *y=k*(dx*sn-dy*c);
            break;
        }
        ++foot_pilot.goal;
        foot_pilot.since=now;
    }
    return NULL;
}

/* Called after a complete, validated observation. The input subsystem
 * checks the actual sample against deliveries of the previous command. */
static void fold_walk_publish(struct fold_drive_call *d, uint64_t now,
                              const gta4_xinput_state_t *pad, int connected) {
    struct fold_drive_state *s=&fd_state;
    float yaw=fold_story_yaw(d);
    if (s->error || d->failed) return;
    if (!foot_pilot.file) {
        if (connected) {fold_drive_fail("walk-busy");return;}
        int fd=openat(s->dir,"fold-p1.csv",O_CREAT|O_EXCL|O_WRONLY|O_NOFOLLOW|O_CLOEXEC,0600);
        if (fd<0) {fold_drive_fail("walk-open");return;}
        foot_pilot.file=fd+1;
        const char header[]="ms,frame,game_ms,x,y,z,yaw,packet,lx,ly,reads,outside,goal,raw_x,raw_y\n";
        if (write(fd,header,sizeof(header)-1)!=sizeof(header)-1) {fold_drive_fail("walk-log");return;}
    }
    float x=0, y=0;
    if (s->story==STORY_WALK && story.foot.ready) {
        const char *error=fold_walk_steer(now,s->pos,yaw,&x,&y);
        if (error) {fold_drive_fail(error);return;}
    }
    int finish=s->story_result!=NULL;
    if (finish && (foot_pilot.goal!=9 || s->story!=STORY_WALK)) {fold_drive_fail("walk-route");return;}
    unsigned reads;
    const char *error=gta4_walk_publish(now,story.packet,s->observations ? pad : NULL,x,y,finish,&reads);
    if (error) {fold_drive_fail(error);return;}
    char line[256];
    int n=snprintf(line,sizeof(line),"%llu,%u,%u,%.6f,%.6f,%.6f,%.5f,%u,%d,%d,%u,%.5f,%u,%.7f,%.7f\n",
                   (unsigned long long)(now-s->start),s->frame,rd32(GVA(0x01B035B4u)),
                   s->pos[0],s->pos[1],s->pos[2],yaw,pad->packet_number,pad->thumb_lx,pad->thumb_ly,
                   reads,story.foot.outside_m,foot_pilot.goal,x,y);
    if (n<=0 || n>=(int)sizeof(line) || write(foot_pilot.file-1,line,n)!=n) fold_drive_fail("walk-log");
    if (finish) {
        if (close(foot_pilot.file-1)) fold_drive_fail("walk-close-log");
        foot_pilot.file=0;
        s->story_result="walk 253=2 254=0";
    }
}
