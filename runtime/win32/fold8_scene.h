#pragma once
/* SC01 is a bounded shot list in the already loaded 953 block. Millimetres
 * relative to the stand, thousandths of unit normals, headings in degrees.
 * Fixed-width decimal keeps the request independent of CE's locale and adb. */
struct fold_scene {
    float x,y,z,nx,ny,lateral,distance,height;
    unsigned count;
    struct {float gap,heading;} pose[5];
};

static int fold_scene_parse(struct fold_scene *s,const char bytes[99]) {
    if (memcmp(bytes,"SC01",4)) return 0;
    int a[19];
    for (unsigned i=0;i<19;++i) {
        int n=0;
        for (unsigned j=0;j<5;++j) {
            unsigned digit=(unsigned)(bytes[4+i*5+j]-'0');
            if (digit>9) return 0;
            n=10*n+(int)digit;
        }
        a[i]=n-50000;
    }
    if (abs(a[0])>24000 || abs(a[1])>24000 || abs(a[2])>1150 ||
        abs(a[3])>1000 || abs(a[4])>1000 ||
        abs(a[3]*a[3]+a[4]*a[4]-1000000)>2500 ||
        abs(a[5])>4000 || a[6]<2400 || a[6]>6500 ||
        a[7]<700 || a[7]>4000 || a[8]<1 || a[8]>5) return 0;
    struct fold_scene p={919.f+a[0]*.001f,-563.f+a[1]*.001f,13.1f+a[2]*.001f,
        a[3]*.001f,a[4]*.001f,a[5]*.001f,a[6]*.001f,a[7]*.001f,(unsigned)a[8],{{0,0}}};
    for (unsigned i=0;i<5;i++) {
        int gap=a[9+2*i], angle=a[10+2*i];
        if (i>=p.count) { if (gap || angle) return 0; continue; }
        if (gap<300 || gap>1200 || angle<0 || angle>=360) return 0;
        p.pose[i].gap=.001f*gap;
        p.pose[i].heading=(float)angle;
    }
    *s=p;
    return 1;
}

static int fold_scene_read(int dir,int allowed,struct fold_scene *s) {
    struct stat st;
    const char *path="fold-pass953-scene";
    if (fstatat(dir,path,&st,AT_SYMLINK_NOFOLLOW)) return errno==ENOENT;
    if (!allowed || !S_ISREG(st.st_mode)) return 0;
    int fd=openat(dir,path,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if (fd<0) return 0;
    char bytes[100];
    int ok=!fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_uid==getuid() &&
        st.st_nlink==1 && st.st_size==99 && read(fd,bytes,sizeof bytes)==99 &&
        fold_scene_parse(s,bytes);
    close(fd);
    return ok;
}
