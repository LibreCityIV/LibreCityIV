// Fixed-tick snapshots of the very same C++ scenes the tests exercise.
// No external data or wall clock. Output goes to stdout only.
#include "spar.hpp"
#include "step.hpp"
#include "board.hpp"
#include <cstdio>
#include <vector>

using namespace motion;
namespace {
struct Cue {
    unsigned tick;
    const char* type;
    Vec site;
};
using Track=std::vector<Cue>;

void point(Vec v) {
    std::printf("%.5f,%.5f,%.5f",v.x,v.y,v.z);
}
void body(const Body& p) {
    std::putchar('[');
    point(p.hips);
    for (Vec v:{p.collar,p.head}) { std::putchar(','); point(v); }
    for (auto l:p.legs)
        for (Vec v:{l.hip,l.knee,l.ankle,l.heel,l.ball}) { std::putchar(','); point(v); }
    for (auto a:p.arms)
        for (Vec v:{a.shoulder,a.elbow,a.fist}) { std::putchar(','); point(v); }
    std::putchar(']');
}
void begin(const char* name, unsigned variant) {
    std::printf(",\"%s%u\":{\"frames\":[",name,variant);
}
void write_events(const Track& events) {
    std::printf("],\"events\":[");
    bool first_event=true;
    for (const auto& e:events) {
        std::printf("%s{\"tick\":%u,\"type\":\"%s\",\"p\":[",first_event?"":",",e.tick,e.type);
        point(e.site);
        std::printf("]}");
        first_event=false;
    }
    std::printf("]}");
}
void steps(unsigned id, bool correction, bool rain, double slip) {
    begin("step",id);
    Step scene(correction,rain,slip);
    Track cues;
    for (unsigned tick=0;tick<=unsigned(walk_duration*hz);++tick) {
        if (tick) std::putchar(',');
        const auto frame=scene.sample(tick);
        body(frame.person);
        if (frame.cue!=StepSound::none)
            cues.push_back({tick,frame.cue==StepSound::dry ? "dry" : "wet",frame.site});
    }
    write_events(cues);
}
void fight(Drill d, Take take) {
    if (take==Take::reaction) begin("reaction",unsigned(d));
    else begin("fight",unsigned(d)*2+(take==Take::align));
    Exchange scene(d,take);
    Track cues;
    for (unsigned tick=0;tick<=finish;tick++) {
        const auto frame=scene.sample(tick);
        if (tick) std::putchar(',');
        std::putchar('[');
        body(frame.persons[0]);
        std::putchar(',');
        body(frame.persons[1]);
        std::putchar(']');
        if (tick==94 && d!=Drill::cancel)
            cues.push_back({tick,"swing",frame.persons[0].arms[0].fist});
        if (tick==reply-14 && d==Drill::counter)
            cues.push_back({tick,"swing",frame.persons[1].arms[1].fist});
        if (frame.cue!=Verdict::unknown)
            cues.push_back({tick,frame.cue==Verdict::hit ? "body" : "guard",frame.site});
    }
    write_events(cues);
}

void sign(board::Trial trial) {
    using namespace board;
    begin("board",unsigned(trial));
    Sign object(mode(trial),1);
    Track cues;
    for (unsigned tick=0;tick<=duration;tick++) {
        const auto cue=frame(object,trial,tick);
        const auto slab=object.pose();
        const bool open=object.query({-3,0,.85},{3,0,.85})==Part::empty;
        std::printf("%s[%.6f,%.6f,%.6f,%d,%d]",tick?",":"",slab.center.x,slab.center.z,
                    slab.angle,int(object.status()),int(open));
        if (cue==Event::knock || cue==Event::fracture)
            cues.push_back({tick,cue==Event::fracture ? "break" : "wood",input(trial).site});
        if (cue==Event::landing) cues.push_back({tick,"land",object.landing()});
    }
    write_events(cues);
}
}

int main() {
    std::printf("{\"hz\":%u,\"release\":%.0f,\"first\":%u,\"reply\":%u,\"guard\":%u,\"cut\":%u",
                hz,control_release*hz,first,reply,intercept,cut);
    std::printf(",\"strike\":%u,\"panel\":[",board::strike);
    point(board::half);
    std::printf("],\"base\":[");
    point(board::base_half);
    std::putchar(']');
    for (unsigned i=0;i<6;++i) {
        steps(i,i%2,i<4,i>=2 && i<4?.05:.02);
        fight(Drill(i),Take::base);
        fight(Drill(i),Take::align);
        if (i==unsigned(Drill::body) || i==unsigned(Drill::guard) || i==unsigned(Drill::counter))
            fight(Drill(i),Take::reaction);
        sign(board::Trial(i));
    }
    std::puts("}");
    return std::ferror(stdout) ? 1 : 0;
}
