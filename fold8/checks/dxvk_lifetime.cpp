// Compile the actual bridge. Only the guest allocator and COM provider are fake.
#include "dxvk_backend.cpp"
#include <cassert>
#include <functional>
#include <thread>
#include <unordered_set>

uint8_t *g_gta4_mem_base;
static bool reject_allocation;
static uint32_t next_va = GTA4_COM_ARENA_BASE;
static constexpr uint32_t test_limit = GTA4_COM_ARENA_BASE + (kDynDirtySlotCap + 64u) * 32u;

uint32_t gta4_d3d9_alloc_guest_obj(gta4_d3d9_obj_kind_t, uint32_t, uint32_t, uint32_t) {
    if (reject_allocation) return 0;
    assert(next_va < test_limit);
    uint32_t va = next_va;
    next_va += 32u;
    return va;
}

void gta4_d3d9_recycle_guest_obj(uint32_t va) {
    assert(lookup_slot(va) == nullptr);
}

static uint32_t heap_top = 0x10000;
static std::unordered_set<uint32_t> allocations;
uint32_t gta4_heap_alloc(uint32_t bytes, int zero) {
    uint32_t va = heap_top;
    heap_top += (bytes + 15u) & ~15u;
    assert(heap_top < GTA4_COM_ARENA_BASE && allocations.insert(va).second);
    if (zero) std::memset(GTA4_PTR(va), 0, bytes);
    return va;
}
int gta4_heap_free(uint32_t va) {
    assert(allocations.erase(va) == 1);
    return 0;
}

// Model DXVK's D3D9Subresource. Distinct interfaces share one reference
// count. Keep the stub alive at zero so an extra Release is detected safely.
struct Owner {
    ULONG refs = 1;
    unsigned extra = 0;
};

struct Interface final : IUnknown {
    Owner &owner;
    unsigned releases = 0;
    explicit Interface(Owner &o) : owner(o) {}
    HRESULT QueryInterface(REFIID, void **) override { std::abort(); }
    ULONG AddRef() override { assert(owner.refs); return ++owner.refs; }
    ULONG Release() override {
        ++releases;
        if (owner.refs) return --owner.refs;
        ++owner.extra;
        return 0;
    }
};

static uint32_t get_child(Interface &child, uint32_t parent, gta4_d3d9_obj_kind_t kind) {
    child.AddRef();  // GetSurfaceLevel / GetVolumeLevel
    return wrap_real_obj(&child, kind, 64, 64, 0, 0, 0, 0, false, parent);
}

template<class Base, class Desc>
struct DynamicBuffer final : Base {
    uint8_t bytes[64]{};
    bool fail = false, locked = false;
    unsigned calls = 0, releases = 0;
    DWORD last_flags = 0;
    HRESULT QueryInterface(REFIID, void **) override { std::abort(); }
    std::function<void()> during_lock;
    ULONG refs = 1;
    ULONG AddRef() override { assert(refs); return ++refs; }
    ULONG Release() override {
        assert(refs);
        if (!--refs) { assert(!locked && !releases); ++releases; }
        return refs;
    }
    HRESULT GetDevice(IDirect3DDevice9 **) override { std::abort(); }
    HRESULT SetPrivateData(REFGUID, const void *, DWORD, DWORD) override { std::abort(); }
    HRESULT GetPrivateData(REFGUID, void *, DWORD *) override { std::abort(); }
    HRESULT FreePrivateData(REFGUID) override { std::abort(); }
    DWORD SetPriority(DWORD) override { std::abort(); }
    DWORD GetPriority() override { std::abort(); }
    void PreLoad() override { std::abort(); }
    D3DRESOURCETYPE GetType() override { std::abort(); }
    HRESULT GetDesc(Desc *) override { std::abort(); }
    HRESULT Lock(UINT offset, UINT size, void **out, DWORD flags) override {
        assert(!locked && offset + size <= sizeof(bytes));
        ++calls;
        if (during_lock) during_lock();
        if (fail) return D3DERR_INVALIDCALL;
        if (flags == D3DLOCK_DISCARD) std::memset(bytes, 0, sizeof(bytes));
        last_flags = flags;
        *out = bytes + offset;
        locked = true;
        return D3D_OK;
    }
    HRESULT Unlock() override { assert(locked); locked = false; return D3D_OK; }
};

static void check_dynamic_buffers() {
    DynamicBuffer<IDirect3DVertexBuffer9, D3DVERTEXBUFFER_DESC> vb;
    DynamicBuffer<IDirect3DIndexBuffer9, D3DINDEXBUFFER_DESC> ib;
    const auto v = wrap_new_obj(&vb, GTA4_D3D9_KIND_VBUFFER, 64, 1, 0, 64, 0, D3DUSAGE_DYNAMIC);
    const auto i = wrap_new_obj(&ib, GTA4_D3D9_KIND_IBUFFER, 64, 1, 0, 64, 0, D3DUSAGE_DYNAMIC);
    note_render_thread(true);
    auto write = [](uint32_t va, unsigned off, int byte, unsigned flags) {
        assert(gta4_dxvk_buf_lock(va, off, 8, 4096, flags) == D3D_OK);
        std::memset(GTA4_PTR(rd32(4096)), byte, 8);
        assert(gta4_dxvk_buf_unlock(va) == D3D_OK);
    };
    write(v, 4, 'A', D3DLOCK_NOOVERWRITE);
    write(v, 0, 'B', D3DLOCK_NOOVERWRITE);
    write(i, 0, 'C', D3DLOCK_DISCARD);
    assert(!vb.calls && !ib.calls && g_dirty_dyn_count == 2);
    vb.fail = true;
    assert(gta4_dxvk_dev_draw_primitive(0, 0, 0, 0) == hr_u32(D3DERR_INVALIDCALL));
    assert(ib.calls == 1 && ib.bytes[0] == 'C' && g_dirty_dyn_count == 1);
    const auto bump = g_dyn_arena_bump;
    dyn_arena_flip(1);
    dyn_arena_flip(2);
    assert(bump && g_dyn_arena_bump == bump);
    // Neither a plain lock nor a full staging queue can overtake a failed write.
    assert(gta4_dxvk_buf_lock(v, 0, 8, 4096, 0) == hr_u32(D3DERR_INVALIDCALL));
    vb.fail = false;
    gta4_dxvk_flush_dynamic_buffers();
    assert(!g_dirty_dyn_count && !std::memcmp(vb.bytes, "BBBBBBBBAAAA", 12));
    assert(gta4_dxvk_buf_lock(v, 0, 8, 4096, 0) == D3D_OK && vb.locked && !vb.last_flags);
    auto *plain = static_cast<uint8_t *>(GTA4_PTR(rd32(4096)));
    assert(!std::memcmp(plain, "BBBBBBBB", 8));
    plain[2] = 'D';
    assert(gta4_dxvk_buf_unlock(v) == D3D_OK && !std::memcmp(vb.bytes, "BBDBBBBBAAAA", 12));
    for (unsigned j = 0; j < kDynMaxSpansPerBuf; ++j) write(i, 0, j, D3DLOCK_NOOVERWRITE);
    ib.fail = true;
    assert(gta4_dxvk_buf_lock(i, 0, 8, 4096, D3DLOCK_NOOVERWRITE) == hr_u32(D3DERR_INVALIDCALL));
    ib.fail = false;
    write(i, 8, 'Y', D3DLOCK_NOOVERWRITE);
    assert(ib.bytes[0] == kDynMaxSpansPerBuf - 1 && g_dirty_dyn_count == 1);
    write(i, 16, 'Z', D3DLOCK_DISCARD);
    gta4_dxvk_flush_dynamic_buffers();
    assert(!g_dirty_dyn_count && !ib.bytes[8] && ib.bytes[16] == 'Z');
    // Release and reuse a still-queued index. Stale data must never reach the new object.
    write(v, 0, 'X', D3DLOCK_NOOVERWRITE);
    assert(!gta4_dxvk_release(v) && vb.releases == 1);
    DynamicBuffer<IDirect3DVertexBuffer9, D3DVERTEXBUFFER_DESC> next;
    const auto w = wrap_new_obj(&next, GTA4_D3D9_KIND_VBUFFER, 64, 1, 0, 64, 0, D3DUSAGE_DYNAMIC);
    write(w, 16, 'W', D3DLOCK_NOOVERWRITE);
    assert(g_dirty_dyn_count == 1);
    gta4_dxvk_flush_dynamic_buffers();
    assert(next.calls == 1 && !next.bytes[0] && next.bytes[16] == 'W');
    // A worker returns the last guest reference and reuses the same slot
    // while the render thread is inside the driver. Neither the old write
    // nor its completion may touch the new binding.
    DynamicBuffer<IDirect3DVertexBuffer9, D3DVERTEXBUFFER_DESC> replacement;
    const auto *old_slot = lookup_slot(w);
    uint32_t replacement_va = 0;
    next.during_lock = [&] {
        std::thread retire([&] {
            gta4_dxvk_release(w);
            replacement_va = wrap_new_obj(&replacement, GTA4_D3D9_KIND_VBUFFER,
                                          64, 1, 0, 64, 0, D3DUSAGE_DYNAMIC);
        });
        retire.join();
        assert(next.refs && lookup_slot(replacement_va) == old_slot);
    };
    write(w, 0, 'R', D3DLOCK_NOOVERWRITE);
#ifdef GTA4_FOLD8_CE
    const auto lost = g_fold_dx.lost.load();
#endif
    gta4_dxvk_flush_dynamic_buffers();
    assert(next.bytes[0] == 'R' && !next.refs && !replacement.calls);
    assert(!lookup_slot(replacement_va)->buf_ever_unlocked);
#ifdef GTA4_FOLD8_CE
    assert(g_fold_dx.lost.load() == lost);
#endif
    // Fill the global queue and check that another slot uses a real Lock.
    std::vector<DynamicBuffer<IDirect3DIndexBuffer9, D3DINDEXBUFFER_DESC>> many(kDynDirtySlotCap);
    for (auto &buf : many) {
        auto va = wrap_new_obj(&buf, GTA4_D3D9_KIND_IBUFFER, 64, 1, 0, 64, 0, D3DUSAGE_DYNAMIC);
        write(va, 0, 'Q', D3DLOCK_NOOVERWRITE);
    }
    assert(g_dirty_dyn_count == kDynDirtySlotCap);
    write(replacement_va, 0, 'F', D3DLOCK_NOOVERWRITE);
    assert(replacement.bytes[0] == 'F' && g_dirty_dyn_count == kDynDirtySlotCap);
    gta4_dxvk_flush_dynamic_buffers();
    assert(!g_dirty_dyn_count);
    for (auto &buf : many) assert(buf.calls == 1 && buf.bytes[0] == 'Q');
    // An outstanding lock also pins its range across a flush and a frame change.
    assert(gta4_dxvk_buf_lock(i, 0, 8, 4096, D3DLOCK_NOOVERWRITE) == D3D_OK);
    auto address = rd32(4096);
    const auto held = g_dyn_arena_bump;
    gta4_dxvk_flush_dynamic_buffers();
    dyn_arena_flip(2);
    assert(g_dirty_dyn_count == 1 && g_dyn_arena_bump == held);
    std::memset(GTA4_PTR(address), 'H', 8);
    assert(gta4_dxvk_buf_unlock(i) == D3D_OK);
    gta4_dxvk_flush_dynamic_buffers();
    assert(!g_dirty_dyn_count && ib.bytes[0] == 'H');
    gta4_dxvk_shutdown();
    assert(next.releases == 1 && ib.releases == 1 && allocations.empty());
    std::puts("PASS: dynamic VB/IB order, retry, readback, capacity, DISCARD and slot reuse");
}

int main() {
    g_gta4_mem_base = static_cast<uint8_t *>(std::calloc(test_limit, 1));
    assert(g_gta4_mem_base);
    {
        Owner owner;
        Interface texture(owner), surface(owner);
        auto parent = wrap_new_obj(&texture, GTA4_D3D9_KIND_TEXTURE);
        auto child = get_child(surface, parent, GTA4_D3D9_KIND_SURFACE);
        assert(gta4_dxvk_release(child) == 1);
        gta4_dxvk_shutdown();
        if (owner.extra == 1 && surface.releases == 2 && texture.releases == 1) {
            std::puts("FAIL: one redundant Release of a shared owner");
            return 42;
        }
        assert(!owner.refs && !owner.extra && surface.releases == 1 && texture.releases == 1);
    }
    {
        Owner owner;
        Interface texture(owner), volume(owner);
        auto parent = wrap_new_obj(&texture, GTA4_D3D9_KIND_VOLTEXTURE);
        auto child = get_child(volume, parent, GTA4_D3D9_KIND_VOLUME);
        assert(get_child(volume, parent, GTA4_D3D9_KIND_VOLUME) == child);
        assert(gta4_dxvk_release(parent) == 2);
        assert(!lookup_slot(parent) && lookup_slot(child));
        assert(gta4_dxvk_addref(child) == 3);
        assert(gta4_dxvk_release(child) == 2);
        gta4_dxvk_shutdown();
        gta4_dxvk_shutdown();
        assert(!owner.refs && !owner.extra && texture.releases == 1 && volume.releases == 3);
    }
    {
        Owner owner;
        Interface texture(owner), surface(owner);
        auto parent = wrap_new_obj(&texture, GTA4_D3D9_KIND_CUBETEXTURE);
        auto child = get_child(surface, parent, GTA4_D3D9_KIND_SURFACE);
        assert(gta4_dxvk_release(child) == 1);
        assert(!lookup_slot(child) && lookup_slot(parent));
        assert(gta4_dxvk_release(parent) == 0);
        assert(!lookup_slot(parent));
        gta4_dxvk_shutdown();
        assert(!owner.refs && !owner.extra);
    }
    {
        Owner owner;
        Interface d3d9(owner);
        d3d9.AddRef(); // An external owner keeps the object alive beyond shutdown.
        auto va = gta4_d3d9_alloc_guest_obj(GTA4_D3D9_KIND_D3D9, 0, 0, 0);
        bind_existing_guest(va, &d3d9, GTA4_D3D9_KIND_D3D9);
        assert(gta4_dxvk_addref(va) == 3);
        gta4_dxvk_shutdown();
        assert(owner.refs == 1 && !owner.extra && d3d9.releases == 2);
        d3d9.Release();
    }
    check_dynamic_buffers();
    {
        Owner owner;
        Interface resource(owner);
        reject_allocation = true;
        assert(!wrap_new_obj(&resource, GTA4_D3D9_KIND_TEXTURE));
        assert(!owner.refs && !owner.extra && resource.releases == 1);
        assert(!g_real_to_guest.count(&resource));
        reject_allocation = false;
    }
    std::free(g_gta4_mem_base);
    std::puts("PASS: child-first, parent-first, repeated Get/AddRef, external owner, repeated shutdown");
}
