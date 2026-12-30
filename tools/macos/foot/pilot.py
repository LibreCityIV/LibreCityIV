"""External P1. Project a world-space heading onto the current gameplay camera."""
from math import cos, sin, hypot, radians

from stage import require

HOME = (892.438, -499.805, 19.429)
# Local offsets and steering radii only. The witness owns all arrival tests.
# Change direction before overshooting the hairpin on the top landing.
WAYPOINTS = ((-.90, -3.15, .45), (-3.80, -3.95, .45), (-4.60, -4.95, .50),
             (-4.05, -5.70, .40), (.95, -5.72, .50), (4.95, -4.95, .40),
             (5.90, -4.20, .40), (6.80, .15, .65), (5.562, 6.805, .70))


class Pilot:
    def __init__(self):
        self.i = 0
        self.since = None

    def step(self, row):
        if row["phase"] == "foot-home":
            return 0., 0.
        require(row["phase"] in ("foot-ready", "foot-in", "foot-out", "foot-stop"), "unknown phase")
        x = float(row["x"])-HOME[0]
        y = float(row["y"])-HOME[1]
        yaw = float(row["yaw"])
        require(hypot(x, y) < 15 and abs(yaw) <= 360, "invalid pose")
        now = int(row["ms"])
        if self.since is None:
            self.since = now
        require(now-self.since < 9000, "waypoint stalled")
        a = radians(yaw)
        while self.i < len(WAYPOINTS):
            tx, ty, radius = WAYPOINTS[self.i]
            dx, dy = tx-x, ty-y
            distance = hypot(dx, dy)
            if distance > radius:
                k = (.76 if self.i < 4 else .84)/distance
                # IV forward is (-sin(yaw),cos(yaw)). Raw P1 has positive Y down.
                return k*(dx*cos(a)+dy*sin(a)), k*(dx*sin(a)-dy*cos(a))
            self.i += 1
            self.since = now
        return 0., 0.
