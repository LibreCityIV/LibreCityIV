#pragma once

/* A bounded, relative director's camera, available only after the fixed
 * carrec gate. Read a complete replacement file on the script thread.
 * Eye XYZ then target XYZ are millimetres. FOV is in tenths of a degree. */
struct fold_visual_camera {
    int command[7];
    uint64_t next;
    int invalid;
    float base[3], subject[3], eye[3], target[3];
};

static int fold_visual_command(int dir, int result[7]) {
    int fd=openat(dir,"camera.txt",O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW);
    if (fd<0) return errno==ENOENT; /* caller zeroed result */
    struct stat st;
    char line[80];
    int ok=!fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_uid==getuid() && st.st_nlink==1 &&
           st.st_size>0 && st.st_size<(off_t)sizeof(line) && read(fd,line,sizeof(line))==st.st_size;
    close(fd);
    if (!ok) return 0;
    line[st.st_size]='\0';
    char *p=line;
    for (unsigned i=0;i<7;i++) {
        char *end;
        long value=strtol(p,&end,10);
        if (end==p || value < (i==2 ? -600 : -1200) || value>1200 ||
            (i==6 && value && (value<250 || value>700))) return 0;
        result[i]=(int)value;
        p=end;
        if (i<6) {
            if (*p!=' ') return 0;
            while (*p==' ') p++;
            if (*p=='\n' || *p=='\r' || *p=='\t') return 0;
        }
    }
    return p+(p<line+st.st_size && *p=='\n') == line+st.st_size;
}

static int fold_visual_offset(struct fold_visual_camera *v) {
    for (unsigned i=0;i<3;i++) {
        v->eye[i]=v->base[i]+v->command[i]*.001f;
        v->target[i]=v->subject[i]+v->command[i+3]*.001f;
    }
    return fold_drive_distance(v->eye,v->target) >= .5f;
}
