#pragma once
#include "stance.hpp"

namespace motion {
// Original offline choreography. All events and action timings are inputs.
// The action observations below stand in for decisions made by a game.
enum class Drill { body, guard, dodge, counter, distance, cancel };
// Marker alignment is a separate hypothesis. The marked point is not
// necessarily where a sleeve or jacket ends.
enum class Take { base, reaction, align };
constexpr unsigned first=108, reply=180, intercept=100, cut=92, finish=324;
constexpr double torso_radius=.136, guard_radius=.056;
constexpr Action outgoing{1,2,1}, incoming{2,1,1};

struct Effort {
    double time;
    int which;
    bool enhanced, attacks, defends, avoids, far, cancelled;
    Verdict sent, received;
    double contact, reaction;

    Vec world(Vec v) const { return which==0 ? v : Vec{-v.x,-v.y,v.z}; }

    Body body() const {
        const double t=time;
        const double at=(which==0?first:reply)/double(hz);
        const double u=t-at;
        const double interrupted=cancelled ? smooth((t-cut/double(hz))/.22) : 0.;
        const double active=attacks ? 1-interrupted : 0.;
        const double prep=active*envelope(u,-.585,-.317,-.27,-.042);
        const double action=active*envelope(u,-.295,.025,.048,.421);
        const double chase=(sent==Verdict::miss ? pulse(t-contact,.103) : 0.)*active;
        const double parry=defends ? envelope(t,.47,.79,1.04,1.389) : 0.;
        const double slip=avoids ? envelope(t,.573,.927,.973,attacks?1.38:1.55) : 0.;
        const double impact=received==Verdict::hit ? pulse(t-reaction,.166) : 0.;
        const double guard=received==Verdict::block ? pulse(t-reaction,.079) : 0.;
        const double kick=sent==Verdict::block ? pulse(t-contact,.06) : 0.;
        const double effort=enhanced ? 1. : 0.;
        const double breath=std::sin(3.21*t+which*1.93);
        const double shift=.077*action-.044*prep;
        const double weight=shift+effort*(.018*action+.032*chase-.023*kick-.057*impact-.020*guard);
        const double facing=which==0 ? 1 : -1;
        const double hip_turn=-.175+facing*(.29*action-.12*prep)+effort*.074*impact;
        const double shoulder_turn=-.295+facing*(.727*action-.27*prep)
                                  +effort*(.13*chase-.20*kick+.23*impact)-.255*slip+.068*parry;
        const Vec base={-.58-(far?.23:0.),0,0};
        const Vec hip=base+Vec{weight-.043*slip,.021*action-.085*slip,
                  .906+.005*breath-.028*prep-.021*action-.083*slip-effort*(.055*impact+.014*guard)};
        const Vec spine=unit({.144+.094*action+.014*prep-.14*slip-.124*impact
                              +effort*(.109*chase-.132*impact-.065*guard-.13*kick),
                              -.488*slip-.008*breath+.055*action+effort*.213*impact,1});
        const Vec lateral=unit(cross(spine,yaw({1,0,0},shoulder_turn)));
        const Vec collar=hip+spine*.49;
        const double head_delay=received==Verdict::hit ? pulse(t-reaction-.04,.104) : 0.;
        const Vec head=collar+unit(spine+Vec{.218+.132*parry+.106*action
                                          +effort*(.19*impact-.196*head_delay),-.205*slip,0})*.208;
        Body pose{};
        pose.hips=world(hip);
        pose.collar=world(collar);
        pose.head=world(head);
        for (int i=0;i<2;++i) {
            const double s=side_sign(i);
            const Vec socket=hip+yaw({0,s*.094,0},hip_turn);
            const double lift=i ? 0 : .275*action+.097*chase;
            const Vec foot=base+Vec{.228*s-.06,s*.158,0};
            const Shoe shoe=roll(foot,i?.051:-.46,-lift,lift>0?ball:both);
            const Vec knee=hinge(socket,shoe.ankle(),{1,.237*s,0},thigh,shin);
            pose.legs[i]={world(socket),world(knee),world(shoe.ankle()),world(shoe.heel),world(shoe.toe())};

            const Vec shoulder=collar+lateral*(.189*s);
            const double extension=i ? .271 : .184;
            Vec target=collar+Vec{extension+.009*breath,.218*s,.052+(i?.02:.047)+.008*breath};
            Vec pole={-.21,s*.35,-1};
            if (i==1 && which==1 && !avoids) {
                target=collar+Vec{.16,.309,.139+.008*breath};
                pole={-.47,.86,-.73};
            }
            if (i==1 && defends) {
                target=mix(target,base+Vec{.398-.053*guard,.064+.035*guard,1.497-.046*guard},parry);
                pole=mix(pole,{.27,.065,-1},parry);
            }
            if (i==which && attacks) {
                const Vec cocked=base+(which ? Vec{.236,.304,1.379} : Vec{.139,-.295,1.372});
                const Vec aimed=base+Vec{.898,.055*s,1.313};
                const auto wind=[&](double phase) {
                    return smooth((phase+.255)/.31)/smooth(.255/.31);
                };
                const bool caught=sent==Verdict::hit || sent==Verdict::block;
                const double elapsed=t-contact;
                const double launch=cancelled ? std::min(u,cut/double(hz)-at) :
                                    (caught?std::min(u,contact-at):u);
                Vec strike=mix(cocked,aimed,wind(launch));
                strike.y+=s*.064*std::sin(pi*std::min(1.,wind(launch)));
                if (caught) {
                    const double follow=pulse(elapsed,.047);
                    strike.x+=follow*(sent==Verdict::hit?.039:-.014);
                    strike.z+=follow*(sent==Verdict::hit?-.008:.025);
                    if (enhanced && sent==Verdict::block) strike.y+=s*.115*pulse(elapsed,.109);
                }
                const double relax=smooth((u-(caught?.025:.063))/(caught?.288:.353));
                const double engage=smooth((u+.564)/.295)*(1-relax)*active;
                target=mix(target,strike,engage);
                pole=mix(pole,{-.16,s*.68,-.76},engage);
            }
            if (i==1 && avoids) {
                target=mix(target,collar+Vec{.318,.086,.102},slip);
                pole=mix(pole,{-.29,.072,-1},slip);
            }
            if (enhanced) target=target+Vec{.008*impact,.056*s*impact,-.066*impact};
            pose.arms[i]=arm(world(shoulder),world(target),world(pole));
        }
        return pose;
    }
};

inline Vec guard_point(const Arm& barrier, Vec fist) {
    const Vec d=barrier.fist-barrier.elbow;
    return barrier.elbow+d*std::clamp(dot(fist-barrier.elbow,d)/dot(d,d),0.,1.);
}

struct PairPose {
    std::array<Body,2> persons;
    Verdict cue=Verdict::unknown;
    Vec site{};
};
class Exchange {
    Drill drill;
    Take take;
    Response a{outgoing.owner}, b{incoming.owner};
public:
    Exchange(Drill d, Take variant) : drill(d), take(variant) {
        a.begin(outgoing,0);
        if (d==Drill::counter) b.begin(incoming,0);
    }

    PairPose sample(unsigned tick) {
        const bool enhanced=take!=Take::base;
        const bool block=drill==Drill::guard, dodge=drill==Drill::dodge || drill==Drill::counter;
        const bool counter=drill==Drill::counter, cancel=drill==Drill::cancel && tick>=cut;
        const double t=tick/double(hz), t0=(block?intercept:first)/double(hz), t1=reply/double(hz);
        a.advance(outgoing,tick,!cancel);
        b.advance(incoming,tick,counter);
        PairPose p;
        p.persons[0]=Effort{t,0,enhanced,true,false,false,false,cancel,a.verdict(),b.verdict(),t0,t1}.body();
        p.persons[1]=Effort{t,1,enhanced,counter,block,dodge,drill==Drill::distance,false,
                            b.verdict(),a.verdict(),t1,t0}.body();
        auto report=[&](Response& r, Action id, int actor, Verdict result) {
            const Vec hand=p.persons[actor].arms[actor].fist;
            const Body& other=p.persons[1-actor];
            const bool stopped=result==Verdict::block;
            const Vec center=stopped ? guard_point(other.arms[1],hand) : other.chest();
            const Vec normal=unit(hand-center);
            const Touch c={center+normal*(stopped?guard_radius:torso_radius),normal,glove};
            if (r.receive({id,tick,result},hand,c)) {
                p.cue=result;
                p.site=c.point;
            }
        };
        if (tick==(block?intercept:first) && !cancel) {
            report(a,outgoing,0,block?Verdict::block:
                   ((dodge || drill==Drill::distance)?Verdict::miss:Verdict::hit));
        }
        if (counter && tick==reply) report(b,incoming,1,Verdict::hit);
        if (take==Take::align) {
            p.persons[0].arms[0]=a.pose(p.persons[0].arms[0],t-t0);
            p.persons[1].arms[1]=b.pose(p.persons[1].arms[1],t-t1);
        }
        return p;
    }
};
}
