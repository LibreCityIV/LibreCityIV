/*
 * runtime/core/dispatch.c
 *
 * O(1) Fibonacci-hashed lifted function lookup table + per-thread
 * Inline Cache (`dispatch_icall`) + native override registration + IAT import
 * thunk router + COM vtable router.
 */
#include "dispatch.h"
#include "mem.h"

#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <unistd.h>

/* ---- Lifted function open-addressing hash table ---- */
typedef struct {
    uint32_t       va;
    gta4_lifted_fn fn;
} fn_slot_t;

typedef struct __attribute__((aligned(64))) {
    fn_slot_t *table;
    uint32_t   mask;
    uint32_t   shift;
    int        trace_imports;
} gta4_disp_hot_t;

static gta4_disp_hot_t g_disp_hot = { NULL, 0u, 0u, 0 };

/* Single-multiply Fibonacci hash */
static inline uint32_t hash_va(uint32_t x) {
    return (x * 0x9E3779B1u) >> g_disp_hot.shift;
}

/* Writers hold g_reg_lock. A release of the count publishes a contiguous
 * prefix of complete entries; acquire readers need no lock. Names and COM
 * handlers stay immutable until shutdown. IAT handlers can be rebound. */
#define GTA4_MAX_IMPORTS 2048u
typedef struct {
    char         dll[64];
    char         name[128];
    gta4_shim_fn fn;
} import_entry_t;

static import_entry_t g_imports[GTA4_MAX_IMPORTS];
static uint32_t       g_import_count = 0u;

/* ---- COM method thunk table ---- */
#define GTA4_MAX_COM_METHODS 4096u
typedef struct {
    char         iface[64];
    char         method[96];
    gta4_shim_fn fn;
} com_method_entry_t;

static com_method_entry_t g_com_methods[GTA4_MAX_COM_METHODS];
static uint32_t           g_com_method_count = 0u;

static pthread_mutex_t g_reg_lock = PTHREAD_MUTEX_INITIALIZER;

enum { REG_OPEN, REG_CLAIMED, REG_FAILED };
static int g_reg_state;

static int registration_error(const char *reason, uint32_t value) {
    if (__atomic_exchange_n(&g_reg_state, REG_FAILED, __ATOMIC_RELAXED) != REG_FAILED) {
        fprintf(stderr, "[dispatch] %s (0x%08X)\n", reason, value);
    }
    return -1;
}

int gta4_dispatch_claim_registration(void) {
    int expected = REG_OPEN;
    if (!g_disp_hot.table ||
        !__atomic_compare_exchange_n(&g_reg_state, &expected, REG_CLAIMED, 0,
                                     __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {
        fprintf(stderr, "[dispatch] registration requires a fresh, initialized table\n");
        return -1;
    }
    return 0;
}

int gta4_dispatch_registration_failed(void) {
    return !g_disp_hot.table || __atomic_load_n(&g_reg_state, __ATOMIC_RELAXED) == REG_FAILED;
}

/* ---- Per-thread 32-entry call / IAT / COM breadcrumb ring buffer ---- */
#define GTA4_BC_RING_SIZE 32u

typedef enum {
    GTA4_BC_NONE = 0,
    GTA4_BC_CALL = 1,
    GTA4_BC_JMP  = 2,
    GTA4_BC_IC_SLOW = 3,
    GTA4_BC_IAT  = 4,
    GTA4_BC_COM  = 5
} gta4_bc_kind_t;

typedef struct {
    uint32_t    seq;
    uint32_t    target_va;
    uint32_t    ret_va;
    uint32_t    esp;
    uint8_t     kind;
    const char *tag1;
    const char *tag2;
} gta4_bc_entry_t;

static _Thread_local gta4_bc_entry_t g_bc_ring[GTA4_BC_RING_SIZE];
static _Thread_local uint32_t        g_bc_seq = 0u;

static inline void record_breadcrumb(uint8_t kind, uint32_t target_va, uint32_t ret_va,
                                     uint32_t esp, const char *tag1, const char *tag2) {
    uint32_t seq = g_bc_seq++;
    gta4_bc_entry_t *e = &g_bc_ring[seq & (GTA4_BC_RING_SIZE - 1u)];
    e->seq       = seq;
    e->target_va = target_va;
    e->ret_va    = ret_va;
    e->esp       = esp;
    e->kind      = kind;
    e->tag1      = tag1;
    e->tag2      = tag2;
}

static inline uint32_t safe_peek_ret_va(const CPU *c) {
    if (!c || !g_gta4_mem_base) return 0u;
    if (c->esp >= GTA4_STACK_BASE && c->esp <= GTA4_STACK_END - 4u) {
        return rd32(c->esp);
    }
    return 0u;
}

static const char *bc_kind_str(uint8_t kind) {
    switch (kind) {
        case GTA4_BC_CALL:    return "CALL";
        case GTA4_BC_JMP:     return "JMP ";
        case GTA4_BC_IC_SLOW: return "IC  ";
        case GTA4_BC_IAT:     return "IAT ";
        case GTA4_BC_COM:     return "COM ";
        default:              return "NONE";
    }
}

void gta4_dispatch_set_trace(int enabled) {
    g_disp_hot.trace_imports = enabled;
}

/* Find the matching entry or the first empty slot. Keep a first-bucket hit
 * off the probe loop; a full table terminates on returning to the start. */
static inline fn_slot_t *find_slot(uint32_t va) {
    fn_slot_t *tbl = g_disp_hot.table;
    if (!tbl || !va) return NULL;
    const uint32_t start = hash_va(va);
    if (GTA4_LIKELY(tbl[start].va == va)) return &tbl[start];
    if (!tbl[start].va) return &tbl[start];
    const uint32_t mask = g_disp_hot.mask;
    for (uint32_t idx = (start + 1u) & mask; idx != start; idx = (idx + 1u) & mask) {
        if (!tbl[idx].va || tbl[idx].va == va) return &tbl[idx];
    }
    return NULL;
}

static inline gta4_lifted_fn lookup_lifted_fn(uint32_t va) {
    const fn_slot_t *slot = find_slot(va);
    return slot && slot->va ? slot->fn : NULL;
}

int gta4_dispatch_register_override(uint32_t va, gta4_lifted_fn fn) {
    if (!g_disp_hot.table || !va || !fn)
        return registration_error("invalid override or uninitialized dispatcher", va);
    fn_slot_t *slot = find_slot(va);
    if (!slot) return registration_error("lookup table full; cannot register VA", va);
    slot->va = va;
    slot->fn = fn;
    return 0;
}

gta4_lifted_fn gta4_dispatch_lookup(uint32_t va) {
    return lookup_lifted_fn(va);
}

void gta4_dispatch_invalidate_ic(CPU *c) {
    if (c) {
        memset(c->ic, 0, sizeof(c->ic));
    }
}

int gta4_dispatch_init(void) {
    gta4_dispatch_shutdown();
    const char *env = getenv("GTA4_TRACE");
    if (env && env[0] == '1') {
        g_disp_hot.trace_imports = 1;
    }

    /* Leave room for native overrides even with an empty input table.
     * Round in 64 bits: the requested size and its next power of two can
     * each overflow a 32-bit index before calloc gets a chance to fail. */
    const uint32_t count = g_gta4_lifted_count;
    const uint64_t required = (uint64_t)count * 3u + 128u;
    uint64_t cap = 1u;
    uint32_t bits = 0u;
    while (cap < required) {
        cap <<= 1;
        ++bits;
    }
    if (cap > UINT32_MAX || cap > SIZE_MAX / sizeof(fn_slot_t))
        return registration_error("lookup table too large for lifted count", count);
    g_disp_hot.table = calloc((size_t)cap, sizeof(fn_slot_t));
    if (!g_disp_hot.table)
        return registration_error("failed to allocate lookup table; slots", (uint32_t)cap);
    g_disp_hot.mask  = (uint32_t)cap - 1u;
    g_disp_hot.shift = 32u - bits;

    for (uint32_t i = 0u; i < count; ++i) {
        const gta4_func_entry_t *entry = &g_gta4_lifted_funcs[i];
        fn_slot_t *slot = find_slot(entry->va);
        if (!slot || slot->va || !entry->fn) {
            gta4_dispatch_shutdown();
            return registration_error("invalid or duplicate lifted VA", entry->va);
        }
        slot->va = entry->va;
        slot->fn = entry->fn;
    }
    return 0;
}

static void (*g_dispatch_fault_handler)(void);

void gta4_dispatch_set_fault_handler(void (*handler)(void)) {
    __atomic_store_n(&g_dispatch_fault_handler, handler, __ATOMIC_RELEASE);
}

static _Noreturn void dispatch_fault(void) {
    void (*handler)(void) = __atomic_load_n(&g_dispatch_fault_handler, __ATOMIC_ACQUIRE);
    if (handler) handler();
    /* No guest recovery frame. Running process destructors from this
     * thread could make a session supervisor join its own guest. */
    _Exit(1);
}

void gta4_dispatch_shutdown(void) {
    gta4_dispatch_set_fault_handler(NULL);
    free(g_disp_hot.table);
    g_disp_hot.table   = NULL;
    g_disp_hot.mask    = 0u;
    g_disp_hot.shift   = 0u;
    __atomic_store_n(&g_import_count, 0u, __ATOMIC_RELEASE);
    __atomic_store_n(&g_com_method_count, 0u, __ATOMIC_RELEASE);
    g_reg_state        = REG_OPEN;
}

static uint32_t append_import_locked(uint32_t idx, const char *dll, const char *name, gta4_shim_fn fn) {
    if (idx >= GTA4_MAX_IMPORTS) return 0u;
    import_entry_t *e = &g_imports[idx];
    snprintf(e->dll, sizeof(e->dll), "%s", dll);
    snprintf(e->name, sizeof(e->name), "%s", name);
    __atomic_store_n(&e->fn, fn, __ATOMIC_RELEASE);
    __atomic_store_n(&g_import_count, idx + 1u, __ATOMIC_RELEASE);
    return GTA4_IAT_THUNK_BASE + idx * 4u;
}

uint32_t gta4_register_import(const char *dll, const char *name, gta4_shim_fn fn) {
    if (!g_disp_hot.table || !dll || !*dll || !name || !*name || !fn ||
        strlen(dll) >= sizeof(g_imports[0].dll) || strlen(name) >= sizeof(g_imports[0].name)) {
        registration_error("invalid import or uninitialized dispatcher", 0u);
        return 0u;
    }
    pthread_mutex_lock(&g_reg_lock);
    const uint32_t count = __atomic_load_n(&g_import_count, __ATOMIC_ACQUIRE);
    for (uint32_t i = 0u; i < count; ++i) {
        if (strcasecmp(g_imports[i].dll, dll) == 0 && strcmp(g_imports[i].name, name) == 0) {
            __atomic_store_n(&g_imports[i].fn, fn, __ATOMIC_RELEASE);
            pthread_mutex_unlock(&g_reg_lock);
            return GTA4_IAT_THUNK_BASE + i * 4u;
        }
    }
    uint32_t va = append_import_locked(count, dll, name, fn);
    pthread_mutex_unlock(&g_reg_lock);
    if (!va) registration_error("GTA4_MAX_IMPORTS exceeded", GTA4_MAX_IMPORTS);
    return va;
}

int gta4_resolve_import(const char *dll, const char *name, uint32_t *out_thunk_va) {
    if (!dll || !name) return 0;
    pthread_mutex_lock(&g_reg_lock);
    const uint32_t count = __atomic_load_n(&g_import_count, __ATOMIC_ACQUIRE);
    for (uint32_t i = 0u; i < count; ++i) {
        if (strcasecmp(g_imports[i].dll, dll) == 0 && strcmp(g_imports[i].name, name) == 0) {
            uint32_t va = GTA4_IAT_THUNK_BASE + i * 4u;
            int resolved = __atomic_load_n(&g_imports[i].fn, __ATOMIC_ACQUIRE) != NULL;
            pthread_mutex_unlock(&g_reg_lock);
            if (out_thunk_va) *out_thunk_va = va;
            return resolved;
        }
    }
    uint32_t va = append_import_locked(count, dll, name, NULL);
    pthread_mutex_unlock(&g_reg_lock);
    if (!va) registration_error("GTA4_MAX_IMPORTS exceeded", GTA4_MAX_IMPORTS);
    if (out_thunk_va) *out_thunk_va = va;
    return 0;
}

uint32_t gta4_lookup_proc_address(const char *dll, const char *name) {
    if (!name) return 0u;
    const uint32_t count = __atomic_load_n(&g_import_count, __ATOMIC_ACQUIRE);
    for (uint32_t i = 0u; i < count; ++i) {
        if ((!dll || strcasecmp(g_imports[i].dll, dll) == 0) &&
            strcmp(g_imports[i].name, name) == 0 &&
            __atomic_load_n(&g_imports[i].fn, __ATOMIC_ACQUIRE) != NULL) {
            return GTA4_IAT_THUNK_BASE + i * 4u;
        }
    }
    return 0u;
}

uint32_t gta4_register_com_method(const char *iface_name, const char *method_name, gta4_shim_fn fn) {
    if (!g_disp_hot.table) {
        registration_error("COM registration before dispatch initialization", 0u);
        return 0u;
    }
    pthread_mutex_lock(&g_reg_lock);
    const uint32_t id = __atomic_load_n(&g_com_method_count, __ATOMIC_ACQUIRE);
    if (id >= GTA4_MAX_COM_METHODS) {
        pthread_mutex_unlock(&g_reg_lock);
        registration_error("GTA4_MAX_COM_METHODS exceeded", GTA4_MAX_COM_METHODS);
        return 0u;
    }
    snprintf(g_com_methods[id].iface, sizeof(g_com_methods[id].iface), "%s",
             iface_name ? iface_name : "IUnknown");
    snprintf(g_com_methods[id].method, sizeof(g_com_methods[id].method), "%s",
             method_name ? method_name : "Unknown");
    g_com_methods[id].fn = fn;
    __atomic_store_n(&g_com_method_count, id + 1u, __ATOMIC_RELEASE);
    pthread_mutex_unlock(&g_reg_lock);
    return GTA4_COM_THUNK_BASE + id * 4u;
}

uint32_t gta4_com_build_vtable(const char *iface_name, const char *const *method_names,
                               const gta4_shim_fn *fns, uint32_t count) {
    if (!g_disp_hot.table || !fns || !count || count > GTA4_MAX_COM_METHODS) {
        registration_error("invalid COM vtable; method count", count);
        return 0u;
    }
    uint32_t vtbl_va = gta4_com_alloc(count * 4u);
    if (!vtbl_va) {
        registration_error("failed to allocate COM vtable; method count", count);
        return 0u;
    }
    for (uint32_t i = 0u; i < count; ++i) {
        const char *mname = (method_names && method_names[i]) ? method_names[i] : "Method";
        uint32_t thunk = gta4_register_com_method(iface_name, mname, fns[i]);
        if (!thunk) return 0u;
        wr32(vtbl_va + i * 4u, thunk);
    }
    return vtbl_va;
}

GTA4_COLD void gta4_dispatch_dump_breadcrumbs(void *file_ptr) {
    FILE *out = file_ptr ? (FILE *)file_ptr : stderr;
    uint32_t total = g_bc_seq;
    uint32_t count = (total < GTA4_BC_RING_SIZE) ? total : GTA4_BC_RING_SIZE;
    fprintf(out, "Last %u dispatch/IAT/COM breadcrumbs (oldest -> newest):\n", count);
    if (count == 0u) return;
    uint32_t start = total - count;
    for (uint32_t i = 0u; i < count; ++i) {
        const gta4_bc_entry_t *e = &g_bc_ring[(start + i) & (GTA4_BC_RING_SIZE - 1u)];
        if (e->tag1 && e->tag2) {
            fprintf(out, "  #%u [%s] target=0x%08X ret=0x%08X esp=0x%08X %s!%s\n",
                    e->seq, bc_kind_str(e->kind), e->target_va, e->ret_va, e->esp, e->tag1, e->tag2);
        } else {
            fprintf(out, "  #%u [%s] target=0x%08X ret=0x%08X esp=0x%08X\n",
                    e->seq, bc_kind_str(e->kind), e->target_va, e->ret_va, e->esp);
        }
    }
}

void gta4_dispatch_dump_crash_info(int fd, const CPU *c) {
    char buf[512];
    if (c) {
        int n = snprintf(buf, sizeof(buf),
                         "[CRASH] Guest CPU State:\n"
                         "  EIP=0x%08X  ESP=0x%08X  EBP=0x%08X  FS_BASE=0x%08X\n"
                         "  EAX=0x%08X  ECX=0x%08X  EDX=0x%08X  EBX=0x%08X\n"
                         "  ESI=0x%08X  EDI=0x%08X  CF=%u ZF=%u SF=%u OF=%u\n",
                         c->eip, c->esp, c->ebp, c->fs_base,
                         c->eax, c->ecx, c->edx, c->ebx,
                         c->esi, c->edi, c->cf, c->zf, c->sf, c->of);
        if (n > 0) (void)write(fd, buf, (size_t)n);

        if (g_gta4_mem_base && c->esp >= GTA4_STACK_BASE && c->esp <= GTA4_STACK_END - 32u) {
            int hlen = snprintf(buf, sizeof(buf), "[CRASH] Guest stack [ESP..ESP+0x1C]:\n");
            if (hlen > 0) (void)write(fd, buf, (size_t)hlen);
            for (uint32_t i = 0u; i < 8u; ++i) {
                int slen = snprintf(buf, sizeof(buf), "  [ESP+0x%02X] = 0x%08X\n",
                                    i * 4u, rd32(c->esp + i * 4u));
                if (slen > 0) (void)write(fd, buf, (size_t)slen);
            }
        }
    } else {
        int n = snprintf(buf, sizeof(buf), "[CRASH] Guest CPU State: <null on current host thread>\n");
        if (n > 0) (void)write(fd, buf, (size_t)n);
    }

    uint32_t total = g_bc_seq;
    uint32_t count = (total < GTA4_BC_RING_SIZE) ? total : GTA4_BC_RING_SIZE;
    int hdr_n = snprintf(buf, sizeof(buf), "[CRASH] Last %u dispatch/IAT/COM breadcrumbs:\n", count);
    if (hdr_n > 0) (void)write(fd, buf, (size_t)hdr_n);
    if (count > 0u) {
        uint32_t start = total - count;
        for (uint32_t i = 0u; i < count; ++i) {
            const gta4_bc_entry_t *e = &g_bc_ring[(start + i) & (GTA4_BC_RING_SIZE - 1u)];
            int blen;
            if (e->tag1 && e->tag2) {
                blen = snprintf(buf, sizeof(buf),
                                "  #%u [%s] target=0x%08X ret=0x%08X esp=0x%08X %s!%s\n",
                                e->seq, bc_kind_str(e->kind), e->target_va, e->ret_va, e->esp,
                                e->tag1, e->tag2);
            } else {
                blen = snprintf(buf, sizeof(buf),
                                "  #%u [%s] target=0x%08X ret=0x%08X esp=0x%08X\n",
                                e->seq, bc_kind_str(e->kind), e->target_va, e->ret_va, e->esp);
            }
            if (blen > 0) (void)write(fd, buf, (size_t)blen);
        }
    }
}

GTA4_COLD void gta4_dump_cpu(const CPU *c, const char *reason, uint32_t target_va) {
    fprintf(stderr,
            "\n==================== GTA4 CPU DIAGNOSTIC ====================\n"
            "Reason: %s  target_va=0x%08X\n"
            "EAX=0x%08X  ECX=0x%08X  EDX=0x%08X  EBX=0x%08X\n"
            "ESP=0x%08X  EBP=0x%08X  ESI=0x%08X  EDI=0x%08X\n"
            "EIP=0x%08X  FS_BASE=0x%08X  CF=%u ZF=%u SF=%u OF=%u\n",
            reason ? reason : "unknown", target_va,
            c->eax, c->ecx, c->edx, c->ebx,
            c->esp, c->ebp, c->esi, c->edi,
            c->eip, c->fs_base, c->cf, c->zf, c->sf, c->of);

    if (g_gta4_mem_base && c->esp >= GTA4_STACK_BASE && c->esp <= GTA4_STACK_END - 32u) {
        fprintf(stderr, "Top 8 stack dwords [ESP..ESP+0x1C]:\n");
        for (uint32_t i = 0u; i < 8u; ++i) {
            fprintf(stderr, "  [ESP+0x%02X] = 0x%08X\n", i * 4u, rd32(c->esp + i * 4u));
        }
    }
    gta4_dispatch_dump_breadcrumbs(stderr);
    fprintf(stderr, "=============================================================\n");
    fflush(stderr);
}

void gta4_recomp_todo(uint32_t va, const char *text) {
    fprintf(stderr, "[RECOMP_TODO] VA=0x%08X: %s\n", va, text ? text : "(null)");
    fflush(stderr);
}

void gta4_fastfail(CPU *c, uint32_t code) {
    fprintf(stderr, "[FASTFAIL] MSVC __fastfail(int 0x29) code=0x%08X\n", code);
    if (c) {
        gta4_dump_cpu(c, "__fastfail (int 0x29)", c->eip);
    }
    abort();
}

static GTA4_NOINLINE GTA4_COLD void trace_call_and_exec(uint8_t kind, CPU *c, uint32_t target_va,
                                                         gta4_lifted_fn fn) {
    record_breadcrumb(kind, target_va, safe_peek_ret_va(c), c->esp, NULL, NULL);
    fn(c);
}

static GTA4_NOINLINE GTA4_COLD void trace_iat(CPU *c, uint32_t target_va, const import_entry_t *e) {
    record_breadcrumb(GTA4_BC_IAT, target_va, safe_peek_ret_va(c), c->esp, e->dll, e->name);
    fprintf(stderr, "[IAT] %s!%s (ret=0x%08X esp=0x%08X)\n",
            e->dll, e->name, rd32(c->esp), c->esp);
}

static GTA4_NOINLINE GTA4_COLD void trace_com_and_exec(CPU *c, uint32_t target_va,
                                                        const com_method_entry_t *m) {
    record_breadcrumb(GTA4_BC_COM, target_va, safe_peek_ret_va(c), c->esp, m->iface, m->method);
    fprintf(stderr, "[COM] %s::%s (this=0x%08X ret=0x%08X)\n",
            m->iface, m->method, rd32(c->esp + 4u), rd32(c->esp));
    m->fn(c);
}

static GTA4_NOINLINE GTA4_COLD void trace_jmp_and_dispatch(CPU *c, uint32_t target_va) {
    record_breadcrumb(GTA4_BC_JMP, target_va, safe_peek_ret_va(c), c->esp, NULL, NULL);
    dispatch(c, target_va);
}

static GTA4_NOINLINE GTA4_COLD void dispatch_slow(CPU *c, uint32_t target_va, gta4_ic_slot_t *ic_slot) {
    /* Synthetic IAT import thunks: 0x0E000000..0x0E0FFFFF */
    if (target_va >= GTA4_IAT_THUNK_BASE && target_va < GTA4_IAT_THUNK_END) {
        uint32_t idx = (target_va - GTA4_IAT_THUNK_BASE) >> 2;
        if (GTA4_LIKELY(idx < __atomic_load_n(&g_import_count, __ATOMIC_ACQUIRE))) {
            const import_entry_t *e = &g_imports[idx];
            /* A replacement cannot invalidate other CPUs' inline caches.
             * Use one handler snapshot per call and never cache it. */
            gta4_shim_fn fn = __atomic_load_n(&e->fn, __ATOMIC_ACQUIRE);
            if (GTA4_UNLIKELY(g_disp_hot.trace_imports != 0)) trace_iat(c, target_va, e);
            if (GTA4_LIKELY(fn != NULL)) {
                fn(c);
                return;
            }
            fprintf(stderr, "[IAT] FATAL: called UNRESOLVED import %s!%s (thunk=0x%08X)\n",
                    e->dll, e->name, target_va);
            gta4_dump_cpu(c, "Unresolved IAT import", target_va);
            dispatch_fault();
        }
        gta4_dump_cpu(c, "Invalid IAT thunk index", target_va);
        dispatch_fault();
    }

    /* Synthetic COM method thunks: 0x0E100000..0x0E17FFFF */
    if (target_va >= GTA4_COM_THUNK_BASE && target_va < GTA4_COM_THUNK_END) {
        uint32_t id = (target_va - GTA4_COM_THUNK_BASE) >> 2;
        if (GTA4_LIKELY(id < __atomic_load_n(&g_com_method_count, __ATOMIC_ACQUIRE))) {
            const com_method_entry_t *m = &g_com_methods[id];
            if (GTA4_LIKELY(m->fn != NULL)) {
                if (GTA4_UNLIKELY(g_disp_hot.trace_imports != 0)) {
                    trace_com_and_exec(c, target_va, m);
                    return;
                }
                if (ic_slot) {
                    ic_slot->fn = m->fn;
                    ic_slot->va = target_va;
                }
                m->fn(c);
                return;
            }
            if (GTA4_UNLIKELY(g_disp_hot.trace_imports != 0)) {
                record_breadcrumb(GTA4_BC_COM, target_va, safe_peek_ret_va(c), c->esp, m->iface, m->method);
                fprintf(stderr, "[COM] %s::%s (this=0x%08X ret=0x%08X)\n",
                        m->iface, m->method, rd32(c->esp + 4u), rd32(c->esp));
            }
            fprintf(stderr, "[COM] WARNING: null handler for %s::%s\n", m->iface, m->method);
            GTA4_RET_STDCALL(c, 1, 0);
            return;
        }
        gta4_dump_cpu(c, "Invalid COM thunk index", target_va);
        dispatch_fault();
    }

    /* Fallback: lifted table check for any VA >= GTA4_COM_THUNK_END */
    if (target_va >= GTA4_COM_THUNK_END && g_disp_hot.table) {
        gta4_lifted_fn fn = lookup_lifted_fn(target_va);
        if (fn) {
            if (ic_slot) {
                ic_slot->fn = fn;
                ic_slot->va = target_va;
            }
            fn(c);
            return;
        }
    }

    gta4_dump_cpu(c, "Unknown dispatch target VA", target_va);
    dispatch_fault();
}

GTA4_COLD void gta4_dispatch_ic_slow(CPU *c, uint32_t target_va, gta4_ic_slot_t *slot) {
    if (GTA4_LIKELY(target_va != 0u && target_va < GTA4_IAT_THUNK_BASE)) {
        gta4_lifted_fn fn = lookup_lifted_fn(target_va);
        if (GTA4_LIKELY(fn != NULL)) {
            if (GTA4_UNLIKELY(g_disp_hot.trace_imports != 0)) {
                trace_call_and_exec(GTA4_BC_IC_SLOW, c, target_va, fn);
                return;
            }
            if (slot) {
                slot->fn = fn;
                slot->va = target_va;
            }
            fn(c);
            return;
        }
    }
    /* Both entry points use the same publication checks for IAT and COM. */
    dispatch_slow(c, target_va, slot);
}

void dispatch(CPU *c, uint32_t target_va) {
    if (GTA4_LIKELY(target_va != 0u && target_va < GTA4_IAT_THUNK_BASE)) {
        const fn_slot_t *slot = find_slot(target_va);
        if (GTA4_LIKELY(slot && slot->va)) {
            if (GTA4_UNLIKELY(g_disp_hot.trace_imports != 0)) {
                trace_call_and_exec(GTA4_BC_CALL, c, target_va, slot->fn);
                return;
            }
            slot->fn(c);
            return;
        }
    }
    dispatch_slow(c, target_va, NULL);
}

void dispatch_jmp(CPU *c, uint32_t target_va) {
    if (GTA4_UNLIKELY(g_disp_hot.trace_imports != 0)) {
        trace_jmp_and_dispatch(c, target_va);
        return;
    }
    dispatch(c, target_va);
}
