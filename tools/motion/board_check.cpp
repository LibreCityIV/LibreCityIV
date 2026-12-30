#include "board.hpp"
#include <cassert>
#include <cstdio>

using namespace motion;
using namespace motion::board;

static Part ray(const Sign& object, double side, double y, double height, double range) {
    return object.query({-side*range,y,height},{side*range,y,height});
}
static void stationary(const Sign& object, bool open) {
    for (double side:{-1.,1.}) {
        assert(ray(object,side,0,.85,3)==(open ? Part::empty : Part::panel));
        assert(ray(object,side,0,.13,3)==Part::base);
        assert(ray(object,side,.51,.85,3)==Part::empty);
    }
}
static void controls() {
    Sign post(Mode::breakable,1);
    auto command=input(Trial::light);
    assert(post.push(command)==Event::knock);
    assert(post.push(command)==Event::none);
    post.unload();
    assert(post.advance()==Event::none);
    assert(ray(post,1,0,.85,3)==Part::empty);
    assert(ray(post,1,0,.13,3)==Part::empty);
    Sign reused(Mode::breakable,2);
    assert(reused.push(input(Trial::fracture))==Event::none);
    const Vec outside{-.028,.78,1.};
    assert(reused.push({2,1,outside,{16,0,0}})==Event::none);
    assert(reused.push({2,2,{-.028,0,1},{-16,0,0}})==Event::none);
    assert(reused.push({2,3,{-.028,0,1},{NAN,0,0}})==Event::none);
    stationary(reused,false);
    assert(reused.push({2,4,{-.028,0,1},{16,0,0}})==Event::fracture);
    reused.unload();
    for (unsigned i=0;i<800;i++) assert(reused.advance()==Event::none);
}
static void canonical() {
    for (auto trial:{Trial::rigid,Trial::flex,Trial::fracture,Trial::light,Trial::glance,Trial::reverse}) {
        Sign object(mode(trial),1);
        bool breaks=trial==Trial::fracture || trial==Trial::reverse;
        unsigned land=0, clear=0, rest=0;
        double angle=0;
        stationary(object,false);
        for (unsigned tick=0;tick<=duration;tick++) {
            const Event cue=frame(object,trial,tick);
            const auto pose=object.pose();
            if (tick==strike) {
                assert(cue==(breaks?Event::fracture:Event::knock));
                assert(object.push(input(trial))==Event::none);
                if (breaks) {
                    const auto cmd=input(trial);
                    assert(std::abs(mass*pose.velocity.x-cmd.impulse.x)<1e-10);
                    assert(std::abs(inertia*pose.spin-cross(cmd.site-pose.center,cmd.impulse).y)<1e-10);
                    stationary(object,false); // the detached collider is still here
                }
            } else if (cue==Event::landing) {
                assert(!land && breaks && std::abs(object.landing().z)<.0003);
                land=tick;
            } else assert(cue==Event::none);
            if (!clear && ray(object,1,0,.85,3)==Part::empty) clear=tick;
            if (clear) for (double side:{-1.,1.}) {
                assert(ray(object,side,0,.85,3)==Part::empty);
                // A loose panel can temporarily occlude the base on a long ray.
                assert(ray(object,side,0,.13,.18)==Part::base);
            }
            if (!rest && object.status()==State::resting) rest=tick;
            angle=std::max(angle,std::abs(pose.angle));
            assert(pose.lowest()>-1e-10 && overlap(pose).depth<1e-10);
        }
        const auto m=object.pose();
        stationary(object,breaks);
        if (breaks) {
            assert(clear==103 && land==120 && rest>land && rest<duration);
            assert(std::abs(std::abs(m.center.x)-1.238)<.002);
            assert(std::abs(m.center.z-half.x)<1e-10);
            assert(object.query({m.center.x,0,1},{m.center.x,0,-1})==Part::panel);
            auto another=input(trial);
            ++another.serial;
            assert(object.push(another)==Event::none);
            for (int k=0;k<480;k++) assert(object.advance()==Event::none);
            assert(length(m.center-object.pose().center)==0 && m.angle==object.pose().angle);
        } else {
            assert(!clear && !land && !rest && object.status()==State::joined);
            assert(std::abs(m.angle)<1e-6);
            if (trial==Trial::rigid) assert(!angle);
            if (trial==Trial::flex) assert(angle>.15 && angle<.17);
            if (trial==Trial::light) assert(angle>.03 && angle<.05);
            if (trial==Trial::glance) assert(angle>0 && angle<.01);
        }
        std::printf("trial %d peak %.2f deg clear %u landing %u sleep %u final %.4f m\n",
                    int(trial),angle*180/pi,clear,land,rest,m.center.x);
    }
}

static void stress() {
    int detached=0, angled=0, blocked=0, late=0, upright=0;
    double max_increase=0, max_total=0;
    for (int i=0;i<=100;++i) for (int j=0;j<=100;++j) {
        const double impulse=9+.21*i, z=.29+.01059*j;
        Sign object(Mode::breakable,1);
        const auto cue=object.push({1,1,{-half.x,0,z},{impulse,0,0}});
        if (cue!=Event::fracture) {
            assert(cue==Event::knock && impulse*(z-pivot.z)<10.00001);
            continue;
        }
        ++detached;
        const double start=object.pose().energy();
        unsigned steps=0, impact=0;
        while (object.status()!=State::resting && steps<2400) {
            const auto old=object.pose();
            impact+=object.advance()==Event::landing;
            auto p=object.pose();
            max_increase=std::max(max_increase,p.energy()-old.energy());
            max_total=std::max(max_total,p.energy()-start);
            assert(p.center.finite() && p.lowest()>-1e-9 && overlap(p).depth<1e-9);
            ++steps;
        }
        assert(object.status()==State::resting && impact==1);
        late+=steps>(duration-strike)*4;
        const auto end=object.pose();
        angled+=std::abs(end.along().z)>.01 && std::abs(end.along().z)<.99;
        upright+=std::abs(end.along().z)>.99;
        if (ray(object,1,0,.85,16)!=Part::empty) ++blocked;
        // Test the old section locally. A longer ray can still hit a slab
        // that landed on its narrow edge at a different location.
        assert(ray(object,1,0,.85,.18)==Part::empty);
    }
    assert(detached>4500 && angled>0 && max_increase<.01 && max_total<.01);
    std::printf("10201 inputs, %d detached, %d angled, %d upright, %d long rays blocked, %d late, "
                "max energy growth %.6f J per step / %.6f above initial\n",
                detached,angled,upright,blocked,late,max_increase,max_total);
}

int main() {
    controls();
    canonical();
    stress();
}
