#ifndef GTA4_COMPOSITION_TRAINING_H
#define GTA4_COMPOSITION_TRAINING_H

#include "../host/benchmark.h"

#ifdef __cplusplus
extern "C" {
#endif

/* GEN sessions have one serialized owner. Begin copies the private directory;
 * finish may publish once, after successful teardown of all guest workers.
 * Cancel on every unsuccessful run. Zero means success. */
int  gta4_pgo_begin(const char *files);
int  gta4_pgo_finish(void);
void gta4_pgo_cancel(void);

#ifdef __cplusplus
}
#endif

#endif
