#pragma once
#include "geometry.hpp"
#include <array>
#include <cstdint>
#include <limits>

namespace motion::board {
// A single slab rotating around +Y, and a fixed foot. Its actual slab
// transform and box dimensions also determine the 3D segment query.
constexpr Vec plinth{0,0,.1375}, base_half{.158,.477,.1375};
constexpr Vec pivot{0,0,.29}, half{.028,.413,.53};
constexpr double mass=5.4, gravity=9.81;
constexpr double inertia=mass*(half.x*half.x+half.z*half.z)/3;
constexpr double hinged=inertia+mass*half.z*half.z;
constexpr double step=1./480;
constexpr unsigned strike=78, duration=360;

enum class Mode { rigid, elastic, breakable };
enum class State { joined, loose, resting, absent };
enum class Part { empty, base, panel };
enum class Event { none, knock, fracture, landing };

struct Blow {
    uint64_t generation, serial;
    Vec site, impulse; // point on slab and external impulse in N s
};
struct Motion {
    Vec center=pivot+Vec{0,0,half.z}, velocity{};
    double angle=0, spin=0;
    Vec normal() const { return {std::cos(angle),0,-std::sin(angle)}; }
    Vec along() const { return {std::sin(angle),0,std::cos(angle)}; }
    Vec local(Vec p) const {
        const Vec d=p-center;
        return {dot(d,normal()),d.y,dot(d,along())};
    }
    Vec point_speed(Vec r) const { return velocity+Vec{r.z,0,-r.x}*spin; }
    double energy() const {
        return .5*(mass*dot(velocity,velocity)+inertia*spin*spin)+mass*gravity*center.z;
    }
    double lowest() const {
        return center.z-std::abs(normal().z)*half.x-std::abs(along().z)*half.z;
    }
};

inline double segment(Vec a, Vec b, Vec radii) {
    double first=0, last=1;
    auto slab=[&](double p, double q, double r) {
        if (p==q) return std::abs(p)<=r;
        const double s=(-r-p)/(q-p), t=(r-p)/(q-p);
        first=std::max(first,std::min(s,t));
        last=std::min(last,std::max(s,t));
        return first<=last;
    };
    return slab(a.x,b.x,radii.x) && slab(a.y,b.y,radii.y) && slab(a.z,b.z,radii.z)
        ? first : std::numeric_limits<double>::infinity();
}

// Edge normals of both boxes suffice for this planar separating-axis test.
// The returned axis points away from the static rectangle.
struct Separation {
    double depth;
    Vec normal;
    bool base_axis;
};
inline Separation overlap(const Motion& m) {
    const Vec u=m.normal(), v=m.along(), delta=m.center-plinth;
    Separation best{1e6,{},false};
    int i=0;
    for (Vec n:{Vec{1,0,0},Vec{0,0,1},u,v}) {
        const double extent=std::abs(n.x)*base_half.x+std::abs(n.z)*base_half.z+
                            std::abs(dot(n,u))*half.x+std::abs(dot(n,v))*half.z;
        const double gap=extent-std::abs(dot(delta,n));
        if (gap<best.depth) best={gap,dot(delta,n)<0?n*(-1):n,i<2};
        ++i;
    }
    return best;
}

class Sign {
    struct Constraint {
        Vec arm{}, normal{};
        double goal=0, normal_sum=0, tangent_sum=0;
    };
    Motion m;
    Mode mode;
    State state=State::joined;
    uint64_t generation, last=0;
    unsigned quiet=0;
    bool sounded=false;
    Vec sound_point{};

    void elastic() {
        // Exact solution of a damped torsion spring over this interval.
        constexpr double damping=7.8, rate=21;
        const double c=std::cos(rate*step), s=std::sin(rate*step), k=std::exp(-damping*step);
        const double a=m.angle, v=m.spin;
        m.angle=k*(a*c+(v+damping*a)*s/rate);
        m.spin=k*(v*c-(damping*v+(rate*rate+damping*damping)*a)*s/rate);
        m.center=pivot+m.along()*half.z;
        m.velocity=m.normal()*(m.spin*half.z);
    }
    void apply(Vec r, Vec impulse) {
        m.velocity=m.velocity+impulse*(1/mass);
        m.spin+=cross(r,impulse).y/inertia;
    }
    double effective(Vec r, Vec axis) const {
        const double x=cross(r,axis).y;
        return 1/(1/mass+x*x/inertia);
    }
    void solve(Constraint& c) {
        const Vec n=c.normal, r=c.arm, tangent{n.z,0,-n.x};
        const double v=dot(m.point_speed(r),n);
        const double sum=std::max(0.,c.normal_sum+effective(r,n)*(c.goal-v));
        apply(r,n*(sum-c.normal_sum));
        c.normal_sum=sum;
        constexpr double friction=.58;
        const double vt=dot(m.point_speed(r),tangent);
        const double drag=std::clamp(c.tangent_sum-effective(r,tangent)*vt,-friction*sum,friction*sum);
        apply(r,tangent*(drag-c.tangent_sum));
        c.tangent_sum=drag;
    }
    Event falling() {
        m.center=m.center+m.velocity*step+Vec{0,0,-.5*gravity*step*step};
        m.velocity.z-=gravity*step;
        m.angle+=m.spin*step;
        const Vec x=m.normal()*half.x, z=m.along()*half.z;
        const std::array<Vec,4> corners={x+z,x-z,z-x,(x+z)*(-1)};
        std::array<Constraint,5> contacts{};
        unsigned count=0;
        Event event=Event::none;
        auto add=[&](Vec r, Vec n, bool ground) {
            const double speed=-dot(n,m.point_speed(r));
            contacts[count++]={r,n,speed>.7 ? .18*speed : 0.};
            if (ground && !sounded && speed>.7) {
                sound_point=m.center+r;
                sounded=true;
                event=Event::landing;
            }
        };
        // Project the current deepest vertex out of either static shape.
        const auto sep=overlap(m);
        if (sep.depth>0) {
            const Vec n=sep.normal;
            m.center=m.center+n*sep.depth;
            Vec lever;
            if (sep.base_axis) {
                lever=corners[0];
                for (auto r:corners) if (dot(r,n)<dot(lever,n)) lever=r;
            } else {
                lever=plinth+Vec{std::copysign(base_half.x,n.x),0,
                                  std::copysign(base_half.z,n.z)}-m.center;
            }
            add(lever,n,false);
        }
        const double floor=m.lowest();
        if (floor<=0) {
            m.center.z-=floor;
            for (auto r:corners) if (m.center.z+r.z<=.0002) add(r,{0,0,1},true);
        }
        if (count) for (int pass=0;pass<12;++pass)
            for (unsigned j=0;j<count;++j) solve(contacts[j]);

        // A slab can come to rest *across* the base and the pavement. Both
        // endpoints of its support interval must bracket the center of mass.
        bool left=false, right=false;
        for (unsigned j=0;j<count;++j) if (contacts[j].normal.z>.5) {
            left |= contacts[j].arm.x<-.01;
            right |= contacts[j].arm.x>.01;
        }
        if (floor<=0 && left && right &&
            length(m.velocity)<.016 && std::abs(m.spin)<.018) {
            if (++quiet>=48) {
                if (sep.depth<-.001 && std::abs(m.along().z)<.00025) {
                    m.angle=pi*.5+pi*std::round((m.angle-pi*.5)/pi);
                    m.center.z=half.x;
                }
                m.velocity={};
                m.spin=0;
                state=State::resting;
            }
        } else quiet=0;
        return event;
    }

public:
    Sign(Mode mode, uint64_t id) : mode(mode), generation(id) {
        if (!id) state=State::absent;
    }
    void unload() { state=State::absent; }
    State status() const { return state; }
    Motion pose() const { return m; }
    Vec landing() const { return sound_point; }

    Part query(Vec from, Vec to) const {
        if (state==State::absent || !from.finite() || !to.finite()) return Part::empty;
        const double base=segment(from-plinth,to-plinth,base_half);
        const double panel=segment(m.local(from),m.local(to),half);
        if (panel<base) return Part::panel;
        return base<=1 ? Part::base : Part::empty;
    }

    Event push(Blow hit) {
        if (state!=State::joined || hit.generation!=generation || hit.serial<=last ||
            !hit.site.finite() || !hit.impulse.finite()) return Event::none;
        last=hit.serial;
        const Vec p=m.local(hit.site), n=m.normal();
        const double j=dot(hit.impulse,n);
        // Only a bounded, inward impulse on a real face is a valid fixture.
        // Tangential speed cannot turn a grazing hit into a break.
        if (std::abs(std::abs(p.x)-half.x)>1e-5 || std::abs(p.y)>half.y ||
            std::abs(p.z)>half.z || p.x*j>=0 || std::abs(j)<.1 || length(hit.impulse)>30)
            return Event::none;
        if (mode==Mode::rigid) return Event::knock;
        const double moment=(p.z+half.z)*j;
        if (mode==Mode::breakable && std::abs(moment)>=10) {
            state=State::loose;
            sound_point=hit.site;
            apply(hit.site-m.center,n*j);
            return Event::fracture;
        }
        m.spin+=moment/hinged;
        m.velocity=n*(m.spin*half.z);
        return Event::knock;
    }

    Event advance() {
        if (state==State::joined && mode!=Mode::rigid) elastic();
        if (state==State::loose) return falling();
        return Event::none;
    }
};

enum class Trial { rigid, flex, fracture, light, glance, reverse };
inline Mode mode(Trial t) {
    return t==Trial::rigid ? Mode::rigid : (t==Trial::flex ? Mode::elastic : Mode::breakable);
}
inline Blow input(Trial t) {
    const double sign=t==Trial::reverse ? -1 : 1;
    return {1,1,{-half.x*sign,0,1.0},
            {sign*(t==Trial::glance ? .65 : t==Trial::light ? 4. : 16.),t==Trial::glance ? 16. : 0,0}};
}
inline Event frame(Sign& object, Trial t, unsigned tick) {
    Event cue=Event::none;
    if (tick) for (int sub=0;sub<4;sub++) {
        const auto event=object.advance();
        if (event!=Event::none) cue=event;
    }
    if (tick==strike) cue=object.push(input(t));
    return cue;
}
}
