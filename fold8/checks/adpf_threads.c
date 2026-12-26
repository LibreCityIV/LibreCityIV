/* The host is macOS. Inject Android thread IDs at the scheduler boundary. */
#include "../../runtime/vcomp/sched_rp6.c"

void fake_game_threads(int32_t main, int32_t render) {
    __atomic_store_n(&g_main_tid, main, __ATOMIC_RELEASE);
    pthread_mutex_lock(&g_adpf_lock);
    adpf_game_threads_locked(render, GTA4_ADPF_TARGET_30HZ_NS);
    pthread_mutex_unlock(&g_adpf_lock);
}
