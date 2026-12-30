#pragma once
#include "geometry.hpp"
#include <cstdint>

namespace motion {

// One instance per actor and leg. Positions belong to a fresh visual pose.
// Contact and support identity must come independently from the caller.
enum Contact : unsigned { air = 0, heel = 1, ball = 2, both = heel | ball };
struct Leg {
    Vec hip, knee, ankle, heel, ball;
    bool valid() const {
        if (!hip.finite() || !knee.finite() || !ankle.finite() || !heel.finite() || !ball.finite())
            return false;
        const double a = length(hip-knee), b = length(knee-ankle), sole = length(ball-heel);
        return a > .05 && a < 2 && b > .05 && b < 2 && sole > .04 && sole < .5 &&
               length(ankle-heel) < .5 && length(ankle-ball) < .5;
    }
};

struct Sample {
    // IDs must include lifetime, not a recycled pointer or a material name.
    uint64_t actor, support, tick;
    double time;
    Frame deck;
    unsigned contact;
    bool eligible; // False for ragdoll, tasks controlling the pose, lost tracking, etc.
};
struct Solution {
    Leg leg;
    Vec shift; // applied ankle displacement in the current support frame
    double turn = 0; // yaw correction in radians about the support normal
    bool reset = false, limited = false, singular = false;
};

class Plant {
    // These are comparison parameters for the offline scene, not CE constants.
    static constexpr double max_shift = .03, max_turn = .10, tau = .05;
    Sample prev{};
    Vec locked_heel{}, locked_ball{}, shift{}, released{};
    double turn = 0, released_turn = 0, release_time = 0;
    unsigned pivot = air;
    bool started = false;

public:
    void reset() { *this = {}; }

    Solution sample(Sample s, const Leg& leg) {
        Solution out{leg, {}};
        if (!s.eligible || !s.actor || !s.support || s.contact > both ||
            !std::isfinite(s.time) || s.time < 0 || !s.deck.origin.finite() ||
            !s.deck.rotation.normalize() || !leg.valid()) {
            reset();
            out.reset = true;
            return out;
        }
        if (!started || s.actor != prev.actor || s.support != prev.support ||
            s.tick <= prev.tick || s.tick-prev.tick != 1 ||
            !(s.time > prev.time && s.time-prev.time <= .1+1e-12)) {
            reset();
            started = out.reset = true;
        }

        const Vec a = s.deck.local(leg.ankle);
        const Vec h = s.deck.local(leg.heel), b = s.deck.local(leg.ball);
        if (!a.finite() || !h.finite() || !b.finite() || length(a) > 1e5) {
            reset();
            out.reset = true;
            return out;
        }
        // Wind down the same displacement on release, even if the foot is
        // planted again quickly. All time is simulation time.
        if (prev.contact && !s.contact) {
            released = shift;
            released_turn = turn;
            release_time = s.time;
        }
        if (!s.contact || !prev.contact) {
            const double u = (s.time-release_time)/tau;
            const double decay = u > 50 ? 0 : (1+u)*std::exp(-u);
            shift = released*decay;
            turn = released_turn*decay;
        }
        const unsigned kept = prev.contact & s.contact;
        if (!(kept & pivot)) pivot = (kept & heel) ? heel : kept;
        if (!pivot) pivot = (s.contact & heel) ? heel : s.contact;
        if (kept == both) {
            const Vec from = (b-h).xy(), to = (locked_ball-locked_heel).xy();
            if (length(from) > .04 && length(to) > .04) {
                const double angle = std::atan2(cross(from,to).z, dot(from,to));
                turn = std::clamp(angle,-max_turn,max_turn);
                out.limited = turn != angle;
            }
        }
        if (kept) {
            const Vec anchor = pivot == heel ? locked_heel : locked_ball;
            const Vec point = pivot == heel ? h : b;
            shift = (anchor-a-yaw(point-a, turn)).xy();
            const double distance = length(shift);
            if (distance > max_shift) {
                shift = shift*(max_shift/distance);
                out.limited = true;
            }
        }

        if (length(shift) > 1e-12 || std::abs(turn) > 1e-12) {
            const double t = solve_joint(leg.hip,leg.knee,leg.ankle,
                                         s.deck.rotation.rotate(shift),out.leg.knee);
            if (!(t > 0)) {
                reset();
                out = {leg, {}, 0, true, true, true};
                return out;
            }
            out.limited |= t < 1;
            out.shift = shift = shift*t;
            out.turn = turn = turn*t;
            out.leg.ankle = leg.ankle + s.deck.rotation.rotate(shift);
            out.leg.heel = s.deck.world(a+shift+yaw(h-a,turn));
            out.leg.ball = s.deck.world(a+shift+yaw(b-a,turn));
        } else {
            shift = {};
            turn = 0;
        }
        // A newly planted marker locks where it arrived *after* solving.
        if ((s.contact & heel) && !(kept & heel)) locked_heel = s.deck.local(out.leg.heel);
        if ((s.contact & ball) && !(kept & ball)) locked_ball = s.deck.local(out.leg.ball);
        prev = s;
        return out;
    }
};
}
