#pragma once
#include "geometry.hpp"
#include <cstdint>

namespace motion {
// A diagnostic distance for a pair of linearly swept markers. It cannot
// authorize an impact or select a victim. Both markers may move.
struct Pass {
    double u, gap;
};
inline Pass closest_pass(Vec a0, Vec a1, Vec b0, Vec b1, double radii) {
    const Vec r=a0-b0, v=(a1-a0)-(b1-b0);
    const double speed2=dot(v,v);
    const double u=speed2 > 0 ? std::clamp(-dot(r,v)/speed2,0.,1.) : 0.;
    return {u,length(r+v*u)-radii};
}

struct Arm {
    Vec shoulder, elbow, fist;
};
enum class Verdict { unknown, miss, block, hit };
struct Action {
    uint64_t owner, target, serial; // generation-bearing identities, ordered serial per owner
    bool same(Action a) const {
        return a.owner==owner && a.target==target && a.serial==serial;
    }
};
struct Observation {
    Action action;
    uint64_t tick;
    Verdict verdict;
};
struct Touch {
    // Surface point and outward normal of the contacted object at the event.
    Vec point, normal;
    double radius;
};

// Per attacker lifetime, under an external task owner. An animation pose
// or a swept test never creates an event. There is deliberately no return
// path to gameplay (no damage, hit stop, task start, root offset or impulse).
class Response {
    Action active{};
    bool tracking=false;
    uint64_t tick=0;
    Verdict result=Verdict::unknown;
    Vec offset{};

public:
    explicit Response(uint64_t owner) : active{owner,0,0} {}

    bool begin(Action a, uint64_t now) {
        if (!a.owner || !a.target || a.target==a.owner || a.owner!=active.owner ||
            a.serial<=active.serial || now<tick) return false;
        active=a;
        tick=now;
        result=Verdict::unknown;
        offset={};
        tracking=true;
        return true;
    }

    // Call once per simulation tick, including the first. Cancel permanently
    // on a gap, changed target, interruption, or a switch to dynamic control.
    bool advance(Action current, uint64_t now, bool eligible) {
        if (!tracking || !current.same(active) || !eligible || now<tick || now-tick>1) {
            tracking=false;
            result=Verdict::unknown;
            offset={};
            return false;
        }
        tick=now;
        return true;
    }

    // The first terminal outcome consumes this action, including a miss.
    // Unknown contact geometry still permits an independently reported cue.
    bool receive(Observation e, Vec fist, Touch c) {
        if (!tracking || !e.action.same(active) || e.tick!=tick || result!=Verdict::unknown ||
            (e.verdict!=Verdict::hit && e.verdict!=Verdict::block && e.verdict!=Verdict::miss))
            return false;
        result=e.verdict;
        if (result==Verdict::miss) return false;
        if (fist.finite() && c.point.finite() && c.normal.finite() &&
            c.radius>.01 && c.radius<.14 && std::abs(length(c.normal)-1)<1e-4) {
            const Vec correction=c.point+c.normal*c.radius-fist;
            // Do not chase an unlikely or far-side contact.
            if (length(correction)<=.022 && dot(fist-c.point,c.normal)>0) offset=correction;
        }
        return true;
    }

    Verdict verdict() const { return result; }
    Arm pose(Arm fresh, double seconds_since_event) const {
        if (!tracking || length(offset)==0 || !(seconds_since_event>=0 && seconds_since_event<.10) ||
            !fresh.shoulder.finite() || !fresh.elbow.finite() || !fresh.fist.finite()) return fresh;
        // Never attach to a moving opponent. Release the stored residual in
        // world space and use a fresh, unmodified chain on every evaluation.
        const Vec delta=offset*(1-smooth(seconds_since_event/.10));
        Vec elbow=fresh.elbow;
        const double part=solve_joint(fresh.shoulder,fresh.elbow,fresh.fist,delta,elbow);
        if (!(part>0)) return fresh;
        return {fresh.shoulder,elbow,fresh.fist+delta*part};
    }
};
}
