#include <atomic>
#include <cassert>
#include <mutex>
#include <thread>
#include <cstdint>

#define GTA4_FOLD8_CE 1
using HRESULT = int;
using BOOL = int;
enum { FALSE = 0, S_OK = 0, D3DQUERYTYPE_EVENT = 8, D3DISSUE_END = 9, D3DGETDATA_FLUSH = 10 };
constexpr bool SUCCEEDED(HRESULT hr) { return hr >= 0; }
constexpr bool FAILED(HRESULT hr) { return hr < 0; }
struct IDirect3DDevice9;
static std::recursive_mutex g_mtx;
static std::atomic<IDirect3DDevice9 *> g_active_device;
static std::atomic<unsigned> g_in_present;
static std::atomic<bool> g_backend_active{true};
namespace fold_batch {
template<class T> struct Ref {
    T *p = nullptr;
    ~Ref() { if (p) p->Release(); }
};
}
struct IDirect3DQuery9 {
    bool released = false;
    void Issue(int) {}
    HRESULT GetData(BOOL *, unsigned, int) { return S_OK; }
    void Release() { assert(!released); released = true; }
};
struct IDirect3DDevice9 {
    unsigned refs = 1;
    IDirect3DQuery9 query;
    bool fail = false, stale = false;
    void AddRef() { assert(refs); ++refs; }
    void Release() { assert(refs); --refs; }
    HRESULT CreateQuery(int, IDirect3DQuery9 **out) {
        // The guest drops its last reference during CreateQuery on the UI
        // thread. Retain the mock at zero so stale access is deterministic.
        std::thread([&] {
            std::lock_guard hold(g_mtx);
            assert(g_active_device.exchange(nullptr) == this);
            Release();
        }).join();
        stale = !refs;
        if (fail) return -1;
        *out = &query;
        return S_OK;
    }
};
#include "wait_surface.inc"
int main() {
    for (bool fail : {false,true}) {
        IDirect3DDevice9 device;
        device.fail = fail;
        g_active_device = &device;
        gta4_dxvk_wait_idle_for_surface_loss();
        assert(!device.stale && !device.refs && device.query.released == !fail);
    }
}
