#include "plant.hpp"
#include <cassert>
#include <cstdio>
#include <limits>
#include <random>

using namespace motion;

static Leg raw(double x, double z = 0, double angle = 0) {
    Vec a{x,0,z+.08};
    return {{0,0,.91},{.14,.02,.51},a,a+yaw({-.06,0,-.08},angle),a+yaw({.14,0,-.08},angle)};
}

static Sample frame(unsigned i, unsigned contact = both) {
    return {11,12,i,i/60.,{},contact,true};
}

static void unchanged(const Leg& a, const Leg& b) {
    assert(a.hip.x == b.hip.x && a.hip.y == b.hip.y && a.hip.z == b.hip.z);
    assert(length(a.knee - b.knee) == 0 && length(a.ankle-b.ankle) == 0);
    assert(length(a.heel - b.heel) == 0 && length(a.ball-b.ball) == 0);
}

static void invariant(const Leg& a, const Solution& s) {
    auto b = s.leg;
    assert(b.valid());
    assert(length(a.hip-b.hip) == 0);
    assert(std::abs(length(a.knee-a.hip)-length(b.knee-b.hip)) < 1e-10);
    assert(std::abs(length(a.knee-a.ankle)-length(b.knee-b.ankle)) < 1e-10);
    assert(std::abs(length(a.ankle-a.heel)-length(b.ankle-b.heel)) < 1e-10);
    assert(std::abs(length(a.ankle-a.ball)-length(b.ankle-b.ball)) < 1e-10);
    assert(std::abs(length(a.heel-a.ball)-length(b.heel-b.ball)) < 1e-10);
    assert(length(s.shift) <= .0300000001 && std::abs(s.turn) <= .1000000001);
    assert(length(a.ankle-b.ankle) <= .0300000001);
}

static void replant() {
    Plant p;
    const auto a = p.sample(frame(0),raw(0));
    unchanged(a.leg,raw(0));
    const auto b = p.sample(frame(1),raw(.015,0,.05));
    assert(!b.reset && !b.limited);
    assert(length(b.leg.heel-a.leg.heel) < 1e-12 && length(b.leg.ball-a.leg.ball) < 1e-12);
    invariant(raw(.015,0,.05),b);
    const auto c = p.sample(frame(2,air),raw(.015,.05,.05));
    assert(length(c.shift-b.shift) < 1e-12 && c.turn==b.turn);
    const auto d = p.sample(frame(3,ball),raw(.013,0,.015));
    assert(length(d.shift) < length(c.shift) && length(d.shift) > .01);
    const auto e = p.sample(frame(4,ball),raw(.013,0,.015));
    assert(length(e.leg.ball-d.leg.ball) < 1e-12);
    // Opposite marker without an overlap: retain the offset, don't connect
    // the two disjoint contact points as if they were one long plant.
    const auto f = p.sample(frame(5,heel),raw(.013,0,.015));
    assert(length(f.shift-e.shift) < 1e-12);
    const auto g = p.sample(frame(6,heel),raw(.08));
    assert(g.limited && length(g.shift) > .0299);
    for (unsigned i=7; i<128; ++i) {
        const auto h = p.sample(frame(i,air),raw(.08));
        if (i==127) unchanged(h.leg,raw(.08));
    }
}

static void boundaries() {
    for (unsigned i=0; i<13; ++i) {
        Plant p;
        p.sample(frame(0),raw(0));
        assert(length(p.sample(frame(1),raw(.02)).shift) > .019);
        auto s = frame(2);
        switch (i) {
            case 0: ++s.actor; break;
            case 1: ++s.support; break;
            case 2: ++s.tick; break;
            case 3: --s.tick; break;
            case 4: s.time = .2; break;
            case 5: s.time = 0; break;
            case 6: s.time = NAN; break;
            case 7: s.eligible = false; break;
            case 8: s.contact = 4; break;
            case 9: s.deck.origin = {0,0,INFINITY}; break;
            case 10: s.deck.rotation.w=.95; break;
            case 11: s.actor=0; break;
            case 12: s.support=0; break;
        }
        auto b = p.sample(s,raw(.021));
        assert(b.reset);
        unchanged(b.leg,raw(.021));
    }
    Plant p;
    auto straight=raw(0);
    straight.knee = (straight.hip+straight.ankle)*.5;
    p.sample(frame(0),raw(-.01));
    auto x = p.sample(frame(1),straight);
    assert(x.singular && x.reset);
    unchanged(x.leg,straight);
    auto bad = raw(0);
    bad.hip.z = NAN;
    auto invalid = p.sample(frame(2),bad);
    assert(invalid.reset && std::isnan(invalid.leg.hip.z));
}

static Leg transform(Frame f, Leg p) {
    return {f.world(p.hip), f.world(p.knee), f.world(p.ankle), f.world(p.heel), f.world(p.ball)};
}

static void moving_deck() {
    for (int first : {heel,ball}) {
        Plant p;
        for (int i=0; i<=60; ++i) {
            const double t = i/60.;
            const unsigned last = both^first;
            const unsigned mode = i < 21 ? first : i < 30 ? both : last;
            auto s = frame(i,mode);
            double sign = i%2 ? -1 : 1;
            s.deck = {{3*t,-2*t,t},{{.8*std::sin(t)*sign,.6*std::sin(t)*sign,0},std::cos(t)*sign}};
            auto a = raw(t*.02);
            // Change the unsupported marker only on a real rigid sole.
            double angle = i<21 ? (20-i)*.01 : i>=30 ? (i-29)*.006 : 0.;
            Vec pivot = mode==ball ? a.ball : a.heel;
            if (mode==ball) angle=-angle;
            auto pitch = [&](Vec v) {
                Vec d=v-pivot;
                return pivot+Vec{d.x*std::cos(angle)-d.z*std::sin(angle),d.y,
                                  d.x*std::sin(angle)+d.z*std::cos(angle)};
            };
            a.heel = pitch(a.heel); a.ball = pitch(a.ball); a.ankle = pitch(a.ankle);
            auto world = transform(s.deck,a);
            auto out = p.sample(s,world);
            assert(!out.limited);
            invariant(world,out);
            if (mode & heel) assert(length(s.deck.local(out.leg.heel)-raw(0).heel) < 1e-11);
            if (mode & ball) assert(length(s.deck.local(out.leg.ball)-raw(0).ball) < 1e-11);
        }
    }
}

static double angle(const Leg& leg) {
    return std::acos(std::clamp(dot(unit(leg.knee-leg.hip),unit(leg.ankle-leg.knee)),-1.,1.));
}
static void stress() {
    std::mt19937 rnd(0x48216u);
    std::uniform_real_distribution<double> value(-1,1);
    double max_knee = 0;
    unsigned limited = 0;
    for (unsigned i=0; i<40000; ++i) {
        Leg l=raw(.3*value(rnd));
        l.hip.y = .08*value(rnd);
        l.knee = (l.hip+l.ankle)*.5+Vec{.25*value(rnd),.03*value(rnd),.1*value(rnd)};
        Plant p;
        p.sample(frame(0),raw(l.ankle.x+.09*value(rnd),0,.2*value(rnd)));
        auto s=p.sample(frame(1),l);
        invariant(l,s);
        assert(dot(l.knee-l.hip,s.leg.knee-l.hip) > 0);
        max_knee = std::max(max_knee,std::abs(angle(l)-angle(s.leg))*180/pi);
        limited += s.limited;
        assert(max_knee <= 8.00001);
    }
    assert(limited && limited<40000);
    std::printf("40000 pose controls, limited=%u, peak bend change=%.6f deg\n",limited,max_knee);
}

int main() {
    replant();
    boundaries();
    moving_deck();
    stress();
}
