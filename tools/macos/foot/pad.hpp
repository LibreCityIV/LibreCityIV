// Mac technical stand only. No guest or observer access. The sender must
// refresh a bounded left-stick command on the host's monotonic clock.
#include <atomic>
#include <cmath>
#include <thread>
#include <time.h>

struct ExternalPad {
    std::atomic<bool> done{false};
    std::thread worker;

    static void send(float x, float y) {
        float axes[6]={x,y};
        gta4_input_inject_pad_motion(0,axes,0,0,-1);
    }
    void start() {
        send(0,0);
        worker=std::thread([this] {
            float last_x=0, last_y=0;
            while (!done) {
                unsigned long long when=0;
                float x=0, y=0;
                char extra;
                FILE *f=fopen("p1.txt","r");
                int fields=f ? fscanf(f,"%llu %f %f %c",&when,&x,&y,&extra) : 0;
                if (f) fclose(f);
                auto now=clock_gettime_nsec_np(CLOCK_MONOTONIC)/1000000;
                if (fields!=3 || when>now || now-when>=220 || !(x*x+y*y<=1.f) ||
                    !access("stop",F_OK) || !access("fold-drive.result",F_OK)) x=y=0;
                if (last_x!=x || last_y!=y) send(x,y);
                last_x=x;
                last_y=y;
                usleep(5000);
            }
            send(0,0);
        });
    }
    void stop() {
        done=true;
        if (worker.joinable()) worker.join();
    }
    ~ExternalPad() { stop(); }
};
