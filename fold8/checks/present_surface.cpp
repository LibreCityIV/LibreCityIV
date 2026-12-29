#include <atomic>
#include <cassert>
#include <chrono>
#include <memory>
#include <mutex>
#include <thread>
#include <cstdint>

#define GTA4_FOLD8_CE 1
#define GTA4_ENABLE_DXVK_NATIVE 1
#include "dxvk_backend.h"

using HRESULT = int;
using BOOL = int;
enum { FALSE = 0, TRUE = 1, S_OK = 0, S_FALSE = 1, D3DQUERYTYPE_EVENT = 8, D3DISSUE_END = 9, D3DGETDATA_FLUSH = 10 };
constexpr bool FAILED(HRESULT hr) { return hr < 0; }
struct IDirect3DDevice9;
static std::recursive_mutex g_mtx;
static std::atomic<IDirect3DDevice9 *> g_active_device;
static std::atomic<unsigned> g_in_present;
static std::atomic<bool> g_backend_active{true};
static int sleeps;
static void count_sleep(std::chrono::milliseconds delay) {
    assert(delay.count() == 2);
    ++sleeps;
    if (g_in_present.load()) --g_in_present;
}

namespace fold_batch {
template<class T> struct Ref {
    T *p = nullptr;
    ~Ref() { if (p) p->Release(); }
};
}
struct Reply {
    HRESULT create = S_OK;
    bool provide = true;
    HRESULT issue = S_OK;
    int pending = 0;
    HRESULT data = S_OK;
    BOOL value = TRUE;
    bool write = true;
};
struct IDirect3DQuery9 {
    Reply reply;
    int issues = 0, polls = 0;
    bool released = false;
    HRESULT Issue(int flags) {
        assert(!released && !issues && flags == D3DISSUE_END);
        ++issues;
        return reply.issue;
    }
    HRESULT GetData(BOOL *value, unsigned size, int flags) {
        assert(!released && issues == 1 && reply.issue == S_OK && size == sizeof(BOOL));
        assert(flags == D3DGETDATA_FLUSH && *value == FALSE);
        if (++polls <= reply.pending) {
            *value = TRUE; // A pending result must never leak into a later poll.
            return S_FALSE;
        }
        if (reply.write) *value = reply.value;
        return reply.data;
    }
    void Release() { assert(!released); released = true; }
};
struct IDirect3DDevice9 {
    unsigned refs = 1;
    IDirect3DQuery9 query;
    bool created = false;
    void AddRef() { assert(refs); ++refs; }
    void Release() {
        assert(refs);
        if (!--refs && query.reply.provide) assert(query.released);
    }
    HRESULT CreateQuery(int type, IDirect3DQuery9 **out) {
        assert(!created && type == D3DQUERYTYPE_EVENT && !*out);
        created = true;
        // The guest drops its last reference during CreateQuery on the UI
        // thread. Retain the mock at zero so stale access is deterministic.
        std::thread([&] {
            std::lock_guard hold(g_mtx);
            assert(g_active_device.exchange(nullptr) == this);
            Release();
        }).join();
        assert(refs == 1);
        if (query.reply.provide) *out = &query;
        return query.reply.create;
    }
};
#include "wait_surface.inc"

void check(Reply reply, gta4_dxvk_surface_wait_t expected, int polls, int delays) {
    for (bool legacy : {false, true}) {
        IDirect3DDevice9 dev;
        dev.query.reply = reply;
        g_active_device = &dev;
        sleeps = 0;
        if (legacy) {
            gta4_d3d9_backend_ops_t ops{};
            ops.wait_idle_for_surface_loss = gta4_dxvk_wait_idle_for_surface_loss;
            ops.wait_idle_for_surface_loss();
        } else {
            assert(gta4_dxvk_wait_for_surface_event() == expected);
        }
        assert(dev.created && !g_active_device && !dev.refs);
        assert(dev.query.released == reply.provide);
        assert(dev.query.issues == int(reply.create == S_OK && reply.provide));
        assert(dev.query.polls == polls && sleeps == delays);
    }
}

int main() {
    IDirect3DDevice9 dev;
    g_active_device = &dev;
    g_backend_active = false;
    assert(gta4_dxvk_wait_for_surface_event() == GTA4_DXVK_WAIT_NO_DEVICE);
    g_backend_active = true;
    g_active_device = nullptr;
    assert(gta4_dxvk_wait_for_surface_event() == GTA4_DXVK_WAIT_NO_DEVICE);
    assert(!sleeps && !dev.created && dev.refs == 1);

    g_active_device = &dev;
    g_in_present = 51;
    assert(gta4_dxvk_wait_for_surface_event() == GTA4_DXVK_WAIT_PRESENT_TIMEOUT);
    assert(sleeps == 50 && g_in_present == 1 && !dev.created && dev.refs == 1);
    g_in_present = 50;
    sleeps = 0;
    assert(gta4_dxvk_wait_for_surface_event() == GTA4_DXVK_WAIT_EVENT_SIGNALED);
    assert(sleeps == 50 && !g_in_present && !dev.refs && dev.query.released);

    check({.create=-1, .provide=false}, GTA4_DXVK_WAIT_CREATE_FAILED, 0, 0);
    check({.create=-1}, GTA4_DXVK_WAIT_CREATE_FAILED, 0, 0);
    check({.create=S_FALSE}, GTA4_DXVK_WAIT_CREATE_FAILED, 0, 0);
    check({.provide=false}, GTA4_DXVK_WAIT_CREATE_FAILED, 0, 0);
    check({.issue=-1}, GTA4_DXVK_WAIT_ISSUE_FAILED, 0, 0);
    check({.issue=S_FALSE}, GTA4_DXVK_WAIT_ISSUE_FAILED, 0, 0);
    check({.data=-1}, GTA4_DXVK_WAIT_GET_DATA_FAILED, 1, 0);
    check({.data=2}, GTA4_DXVK_WAIT_UNCONFIRMED, 1, 0);
    check({.value=FALSE}, GTA4_DXVK_WAIT_UNCONFIRMED, 1, 0);
    check({.value=2}, GTA4_DXVK_WAIT_UNCONFIRMED, 1, 0);
    check({.pending=1, .write=false}, GTA4_DXVK_WAIT_UNCONFIRMED, 2, 1);
    check({.pending=2, .data=-1}, GTA4_DXVK_WAIT_GET_DATA_FAILED, 3, 2);
    check({.pending=250}, GTA4_DXVK_WAIT_EVENT_TIMEOUT, 250, 250);
    check({.pending=249}, GTA4_DXVK_WAIT_EVENT_SIGNALED, 250, 249);
    check({}, GTA4_DXVK_WAIT_EVENT_SIGNALED, 1, 0);
}
