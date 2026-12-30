#include "framing.hpp"
#include "spar.hpp"
#include "step.hpp"
#include <cassert>
#include <cstdio>
#include <random>

using namespace motion;
static void check(Vec a, Vec b, double size) {
    assert(a.finite() && b.finite() && std::abs(length(a-b)-size)<1e-10);
}
static void anatomy(const Body& body) {
    check(body.collar,body.hips,.49);
    for (const auto& a: body.arms) {
        check(a.shoulder,a.elbow,upper);
        check(a.elbow,a.fist,fore);
        assert(length(a.shoulder-a.fist)>.205);
    }
    for (const auto& leg: body.legs) {
        check(leg.hip,leg.knee,thigh);
        check(leg.knee,leg.ankle,shin);
        check(leg.heel,leg.ball,.2);
        check(leg.ankle,leg.heel,.1);
        assert(leg.heel.z>=-1e-12 && leg.ball.z>=-1e-12);
    }
}

static void contacts() {
    for (double slip:{0.,.02,.05}) for (bool rain:{false,true}) {
        Step raw(false,rain,slip), corrected(true,rain,slip);
        unsigned wet=0, dry=0;
        Vec anchor{};
        double drift=0, remaining=0;
        for (unsigned tick=0;tick<=unsigned(walk_duration*hz);++tick) {
            const auto a=raw.sample(tick), b=corrected.sample(tick);
            anatomy(a.person);
            anatomy(b.person);
            check(a.person.hips,b.person.hips,0);
            assert(a.released==b.released && b.released==(tick>=105));
            assert(a.cue==b.cue && a.foot==b.foot);
            check(a.site,b.site,0);
            const auto foot=a.person.legs[0].heel;
            if (tick==90) anchor=foot;
            if (tick>=90) {
                drift=std::max(drift,length(foot-anchor));
                remaining=std::max(remaining,length(b.person.legs[0].heel-anchor));
            }
            if (a.cue==StepSound::wet) {
                assert(tick==90 && a.foot==0 && puddle(a.site));
                ++wet;
            }
            if (a.cue==StepSound::dry) ++dry;
        }
        assert(wet==unsigned(rain) && wet+dry==3);
        assert(std::abs(drift-slip)<1e-10);
        assert(std::abs(remaining-std::max(0.,slip-.03))<1e-10);
        if (rain) std::printf("heel %.2f -> %.2f mm, %u wet, release tick 105\n",drift*1e3,remaining*1e3,wet);
    }
    Step seek(true);
    seek.sample(87);
    assert(seek.sample(90).cue==StepSound::none);
    assert(seek.sample(90).cue==StepSound::none);
    assert(seek.sample(91).cue==StepSound::none);
}

static void ownership() {
    const auto hit=Verdict::hit, miss=Verdict::miss;
    const Action next{1,2,2}, replaced{1,3,1}, respawn{3,2,1};
    const Arm start=arm({0,0,0},{.53,.1,.02},{0,1,-1});
    const Vec fist=start.fist;
    const Touch surface{fist+Vec{glove+.01,0,0},{-1,0,0},glove};
    const Observation now{outgoing,8,hit};
    for (int mode=0;mode<9;mode++) {
        Response state{1};
        assert(!state.begin(respawn,6) && !state.begin({1,1,1},6));
        assert(state.begin(outgoing,7));
        assert(!state.receive(now,fist,surface)); // future
        assert(state.advance(outgoing,8,true));
        assert(!state.receive({outgoing,7,hit},fist,surface)); // late
        assert(!state.receive({replaced,8,hit},fist,surface));
        assert(!state.receive({outgoing,8,Verdict::unknown},fist,surface));
        if (mode==0) assert(!state.advance(outgoing,8,false));
        if (mode==1) assert(!state.advance(replaced,8,true));
        if (mode==2) assert(!state.advance(outgoing,10,true));
        if (mode==3) assert(!state.advance(respawn,8,true));
        if (mode==4) assert(!state.receive({outgoing,8,miss},fist,surface));
        if (mode==5) assert(state.receive(now,fist,{}));
        if (mode==6) assert(state.receive(now,fist,{fist+Vec{.15,0,0},{-1,0,0},glove}));
        if (mode==7) assert(state.receive(now,fist,{{NAN,0,0},{-1,0,0},glove}));
        if (mode==8) {
            assert(state.receive(now,fist,surface));
            check(state.pose(start,0).fist,fist,.01);
            check(state.pose(start,.05).fist,fist,.005);
            check(state.pose(start,.10).fist,fist,0);
            check(state.pose(start,-.01).fist,fist,0);
            assert(!state.receive(now,fist,surface));
            assert(!state.advance(outgoing,9,false));
        }
        assert(!state.begin(outgoing,8));
        assert(!state.receive(now,fist,surface));
        check(state.pose(start,0).fist,fist,0);
        assert(state.begin(next,12));
        assert(!state.receive({outgoing,12,hit},fist,surface));
        assert(state.receive({next,12,Verdict::block},fist,surface));
        assert(!state.receive({next,12,hit},fist,surface));
        check(state.pose(start,0).fist,fist,.01);
    }
}

static void sweeps() {
    // At either endpoint there is a gap. Between them both markers cross.
    const Vec a{-.2,0,0}, b{.2,0,0};
    auto p=closest_pass(a,b,b,a,.1);
    assert(p.u==.5 && p.gap==-.1);
    p=closest_pass(a,b,a,b,.1);
    assert(p.u==0 && p.gap==-.1);
    p=closest_pass(a,b,a+Vec{0,.2,0},b+Vec{0,.2,0},.1);
    assert(p.u==0 && p.gap==.1);

    // Independent dense bounds and analytic time reversal for arbitrary
    // relative velocities. Distance is 1-Lipschitz in travelled metres.
    std::mt19937 rng(31);
    std::uniform_real_distribution<double> value(-1,1);
    const auto point=[&](){return Vec{value(rng),value(rng),value(rng)};};
    for (int n=0;n<10000;++n) {
        const Vec a0=point(),a1=point(),b0=point(),b1=point();
        auto hit=closest_pass(a0,a1,b0,b1,.15);
        const auto reverse=closest_pass(a1,a0,b1,b0,.15);
        assert(std::abs(reverse.gap-hit.gap)<1e-12);
        double slow=1e3;
        for (int k=0;k<=64;k++) {
            double u=k/64.;
            slow=std::min(slow,length(mix(a0,a1,u)-mix(b0,b1,u))-.15);
        }
        assert(slow+1e-12>=hit.gap && slow-hit.gap<=length(a0-a1-b0+b1)/128.+1e-12);
    }
}

static void scenarios() {
    for (auto scene:{Drill::body,Drill::guard,Drill::dodge,Drill::counter,Drill::distance,Drill::cancel}) {
        Exchange base(scene,Take::base), detail(scene,Take::align), common(Drill::body,Take::align);
        Exchange response(scene,Take::reaction);
        PairPose prev{}, start{};
        int count=0;
        double gap=1, guard=1, before=0, after=0, fastest=0;
        for (unsigned t=0;t<=finish;t++) {
            const auto a=base.sample(t), b=detail.sample(t), ref=common.sample(t), c=response.sample(t);
            if (!t) start=b;
            assert(a.cue==b.cue && b.cue==c.cue);
            check(b.site,c.site,0);
            if (t<cut || (scene!=Drill::cancel && t<intercept))
                check(b.persons[0].arms[0].fist,ref.persons[0].arms[0].fist,0);
            for (int i:{0,1}) {
                anatomy(a.persons[i]);
                anatomy(b.persons[i]);
                anatomy(c.persons[i]);
                check(b.persons[i].hips,c.persons[i].hips,0);
                check(b.persons[i].collar,c.persons[i].collar,0);
                check(b.persons[i].head,c.persons[i].head,0);
                for (int j:{0,1}) {
                    const auto& self=b.persons[i];
                    const auto& other=b.persons[1-i];
                    check(self.legs[j].ball,start.persons[i].legs[j].ball,0);
                    const Arm& arm=self.arms[j];
                    const auto& plain=c.persons[i].arms[j];
                    check(arm.shoulder,plain.shoulder,0);
                    unsigned event=i==1 ? reply : (scene==Drill::guard ? intercept : first);
                    const bool contacted=i==1 ? scene==Drill::counter :
                        (scene==Drill::body || scene==Drill::guard);
                    if (!contacted || i!=j || t<event || t>=event+hz/10) {
                        check(arm.fist,plain.fist,0);
                        check(arm.elbow,plain.elbow,0);
                    } else assert(length(arm.fist-plain.fist)<=.022);
                    assert(length(arm.fist-other.head)>.17);
                    if (t) {
                        auto from=prev.persons[i].arms[j];
                        fastest=std::max(fastest,length(arm.elbow-from.elbow)*hz);
                        fastest=std::max(fastest,length(arm.fist-from.fist)*hz);
                    }
                    for (int k:{0,1}) {
                        const auto& barrier=other.arms[k];
                        assert(length(arm.fist-barrier.fist)>glove*2);
                        const Vec closest=guard_point(barrier,arm.fist);
                        assert(length(arm.fist-closest)>glove+guard_radius-1e-9);
                    }
                }
            }
            if (t) {
                const auto& one=prev.persons;
                const auto& two=b.persons;
                Vec h0=one[0].arms[0].fist, h1=two[0].arms[0].fist;
                auto pass=closest_pass(h0,h1,one[1].chest(),two[1].chest(),glove+torso_radius);
                gap=std::min(gap,pass.gap);
                if (t<=145) guard=std::min(guard,length(h1-guard_point(two[1].arms[1],h1))-glove-guard_radius);
            }
            if (b.cue!=Verdict::unknown) {
                ++count;
                const bool blocked=scene==Drill::guard;
                assert(b.cue==(blocked?Verdict::block:Verdict::hit));
                assert(t==(blocked?intercept:(scene==Drill::counter?reply:first)));
                const int i=scene==Drill::counter;
                before=length(a.persons[i].arms[i].fist-a.site)-glove;
                after=length(b.persons[i].arms[i].fist-b.site)-glove;
                check(a.persons[i].arms[i].fist,c.persons[i].arms[i].fist,0);
                assert(before>.009 && before<.016 && std::abs(after)<1e-10);
            }
            prev=b;
        }
        assert(count==(scene==Drill::body || scene==Drill::guard || scene==Drill::counter));
        assert(fastest < 6);
        if (scene!=Drill::body) assert(gap>.15);
        if (scene==Drill::dodge || scene==Drill::counter) assert(guard>.07);
        std::printf("drill %d · cue %d · gap %.2f -> %.3f mm · first pass %.2f, sleeve %.2f mm · peak %.2f m/s\n",
                    int(scene),count,before*1e3,after*1e3,gap*1e3,guard*1e3,fastest);
    }
}

static void framing() {
    // Measured first step for the unarmed camera with stick sample 192.
    const Framing start{60,0,0}, first_update{52.5f,-.005375f,-.005375f};
    auto equal=[](Framing a, Framing b) {
        assert(a.fov_degrees==b.fov_degrees && a.pitch==b.pitch && a.increment==b.increment);
    };
    equal(retime_lock(start,first_update,0,true),start);
    equal(retime_lock(start,first_update,1.f/30,true),first_update);
    equal(retime_lock(start,first_update,1.f/60,false),first_update);
    for (float dt: {-1.f,.07f,NAN,INFINITY})
        equal(retime_lock(start,first_update,dt,true),first_update);
    for (auto changed: {Framing{55,-.005375f,-.005375f},Framing{52.5f,0,-.005375f}})
        equal(retime_lock(start,changed,1.f/60,true),changed);
    for (float fov: {NAN,0.f,180.f,INFINITY})
        equal(retime_lock({fov,0,0},first_update,1.f/60,true),first_update);

    // Independent 30 Hz control. Two ticks with held deflection, then release.
    auto sample=[](Framing state, bool held) {
        const float delta=.75f*state.increment-(held?.005375f*state.fov_degrees/60.f:0.f);
        return Framing{(state.fov_degrees+45.f)*.5f,state.pitch+delta,delta};
    };
    Framing expected=start;
    for (bool held: {true,true,false,false}) expected=sample(expected,held);
    for (int n: {1,2,3,4,6,8}) {
        Framing result=start;
        for (int i=0;i<2*n;++i)
            result=retime_lock(result,sample(result,i<n),1.f/(15*n),true);
        assert(std::abs(result.fov_degrees-expected.fov_degrees)<1e-5f);
        assert(std::abs(result.pitch-expected.pitch)<1e-7f);
        assert(std::abs(result.increment-expected.increment)<1e-7f);
    }
}

int main() {
    framing();
    contacts();
    ownership();
    sweeps();
    scenarios();
    std::puts("verified 10000 sweeps and six exchanges");
}
