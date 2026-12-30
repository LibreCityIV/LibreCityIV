// Fixed-width, numeric stdin/stdout adapter for measure.py. One foot per stream.
#include "plant.hpp"
#include <iomanip>
#include <iostream>

using namespace motion;

static void read(Vec& v) { std::cin >> v.x >> v.y >> v.z; }
static void write(Vec v) { std::cout << v.x << ' ' << v.y << ' ' << v.z << ' '; }

int main() {
    Plant plant;
    std::cout << std::setprecision(17);
    Sample s{};
    Leg pose;
    while (std::cin >> s.tick) {
        s.actor = 1;
        std::cin >> s.time >> s.contact >> s.support >> s.eligible;
        read(s.deck.origin);
        read(s.deck.rotation.v);
        std::cin >> s.deck.rotation.w;
        read(pose.ball);
        read(pose.heel);
        read(pose.hip);
        read(pose.knee);
        read(pose.ankle);
        if (!std::cin || !pose.valid() || !s.deck.rotation.normalize()) return 2;
        const Solution out = plant.sample(s,pose);
        write(out.leg.ball);
        write(out.leg.heel);
        write(out.leg.knee);
        write(out.leg.ankle);
        std::cout << out.reset << ' ' << out.limited << ' ' << out.singular << '\n';
    }
    return std::cin.eof() && std::cout ? 0 : 1;
}
