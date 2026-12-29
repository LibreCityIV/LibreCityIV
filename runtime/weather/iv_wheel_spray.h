#pragma once

#ifdef __cplusplus
extern "C" {
#endif

/* Opt in before starting guest threads. Reset on each game start. */
void gta4_wheel_spray_start(int enabled);
/* Independent. Uses the same particle setter, including on foot. */
void gta4_street_gust_start(int enabled);
/* Let a passing wet tyre disturb nearby manhole steam. */
void gta4_street_wake_start(int enabled);

#ifdef __cplusplus
}
#endif
