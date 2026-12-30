#pragma once
#include "stance.hpp"

namespace motion {
// Crossing a known wet region and solving the sole are independent.
// This is an authored surface, not an assumption about a game's material.
inline bool puddle(Vec p) {
    return p.y>=-.391 && p.y<=.012+.022*std::sin(12*p.x) &&
           p.x>-.44 && p.x<.34+.035*std::sin(p.y*18);
}
enum class StepSound { none, dry, wet };
struct StepPose {
    Body person{};
    int foot=-1;
    StepSound cue=StepSound::none;
    Vec site{};
    bool released=false;
};
class Step {
    std::array<Plant,2> plants;
    std::array<unsigned,2> old{};
    uint64_t previous=0;
    bool started=false;
    const bool stabilize, water;
    const double slip;
public:
    Step(bool correction, bool rain=true, double error=.020)
        : stabilize(correction), water(rain), slip(error) {}

    StepPose sample(unsigned tick) {
        const double t=tick/double(hz);
        StepPose result;
        result.released=t>=control_release;
        std::array<Leg,2> legs;
        for (int i=0;i<2;++i) {
            const Shoe s=shoe(t,i,slip);
            const Leg fresh=authored_leg(t,i,s);
            auto out=plants[i].sample({1,1,tick,t,{},s.contact,true},fresh);
            legs[i]=stabilize ? out.leg : fresh;
            if (started && tick==previous+1 && !old[i] && s.contact) {
                result.foot=i;
                result.site=s.contact & heel ? s.heel : s.toe();
                result.cue=water && puddle(result.site) ? StepSound::wet : StepSound::dry;
            }
            old[i]=s.contact;
        }
        started=true;
        previous=tick;
        result.person=walking(t,legs);
        return result;
    }
};
}
