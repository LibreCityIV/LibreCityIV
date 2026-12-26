#pragma once

#ifdef __cplusplus
extern "C" {
#endif

/* Called immediately before host _exit. Fold8 training belongs to the
 * session owner and must never be published through this hook. */
void gta4_pgo_flush_profile(void);

#ifdef __cplusplus
}
#endif
