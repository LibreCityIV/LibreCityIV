#pragma once

#ifdef __cplusplus
extern "C" {
#endif

/* Opt in before starting guest threads. Reset on each game start. */
void gta4_wheel_spray_start(int enabled);
/* Independently enlarge an existing fast tyre plume on wet pavement. */
void gta4_wheel_plume_start(int enabled);
/* Independent. Uses the same particle setter, including on foot. */
void gta4_street_gust_start(int enabled);
/* Let a passing wet tyre disturb nearby manhole steam. */
void gta4_street_wake_start(int enabled);

#ifdef GTA4_MAC_CITY
/* Scene pump only. Enable to reset cumulative counts, report before
 * disabling. Counts reflect altered updates, not unique particles. */
void gta4_street_fx_probe(int on);
void gta4_street_fx_report(unsigned ms);
#endif

#ifdef __cplusplus
}
#endif
