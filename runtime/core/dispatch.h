/*
 * runtime/core/dispatch.h
 *
 * Central lifted-function dispatcher (sorted/hashed table + per-thread
 * Inline Cache), native override registration and IAT/COM thunk router.
 */
#ifndef GTA4_RECOMP_DISPATCH_H
#define GTA4_RECOMP_DISPATCH_H

#include <stdint.h>
#include "cpu.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Lifted function table contract (defined by libgta4_lifted_*.a or test stub) */
typedef struct {
    uint32_t       va;
    gta4_lifted_fn fn;
} gta4_func_entry_t;

extern const gta4_func_entry_t g_gta4_lifted_funcs[];
extern const uint32_t          g_gta4_lifted_count;

/* Shim callback type */
typedef void (*gta4_shim_fn)(CPU *c);

/* Calling convention helpers for x86-32 shims */
#define GTA4_ARG(c, n)                 rd32((c)->esp + 4u + 4u * (uint32_t)(n))
#define GTA4_ARG64(c, n)               ((uint64_t)GTA4_ARG((c), (n)) | ((uint64_t)GTA4_ARG((c), (n) + 1u) << 32))
#define GTA4_RET_STDCALL(c, nargs, v)  do { (c)->eax = (uint32_t)(v); (c)->esp += 4u + 4u * (uint32_t)(nargs); } while (0)
#define GTA4_RET_STDCALL_VOID(c, n)    do { (c)->esp += 4u + 4u * (uint32_t)(n); } while (0)
#define GTA4_RET_CDECL(c, v)           do { (c)->eax = (uint32_t)(v); (c)->esp += 4u; } while (0)
#define GTA4_RET_CDECL_VOID(c)         do { (c)->esp += 4u; } while (0)
#define GTA4_RET_THISCALL(c, nargs, v) do { (c)->eax = (uint32_t)(v); (c)->esp += 4u + 4u * (uint32_t)(nargs); } while (0)

/* Compatibility aliases */
#define DW8_ARG                 GTA4_ARG
#define DW8_ARG64               GTA4_ARG64
#define DW8_RET_STDCALL         GTA4_RET_STDCALL
#define DW8_RET_STDCALL_VOID    GTA4_RET_STDCALL_VOID
#define DW8_RET_CDECL           GTA4_RET_CDECL
#define DW8_RET_CDECL_VOID      GTA4_RET_CDECL_VOID
#define DW8_RET_THISCALL        GTA4_RET_THISCALL

/* Dispatcher initialization & teardown */
int  gta4_dispatch_init(void);
void gta4_dispatch_shutdown(void);
/* Install before guest entry. Remains valid through worker drainage. */
void gta4_dispatch_set_fault_handler(void (*handler)(void));
void gta4_dispatch_set_trace(int enabled);

/* Before the first guest call, the startup thread may claim the registration
 * pass once per successful init. Failures in the registration primitives
 * remain visible even when a void registrar discarded the return value. */
int gta4_dispatch_claim_registration(void);
int gta4_dispatch_registration_failed(void);

/* Override a nonzero VA before dispatch starts. Replacing an existing entry
 * also works in a full table; registering a new key then returns -1. */
int            gta4_dispatch_register_override(uint32_t va, gta4_lifted_fn fn);
gta4_lifted_fn gta4_dispatch_lookup(uint32_t va);
void           gta4_dispatch_invalidate_ic(CPU *c);

/* Import shim registration & resolution */
uint32_t gta4_register_import(const char *dll, const char *name, gta4_shim_fn fn);
int      gta4_resolve_import(const char *dll, const char *name, uint32_t *out_thunk_va);
uint32_t gta4_lookup_proc_address(const char *dll, const char *name);

/* COM method thunk registration (returns synthetic VA in 0x0E100000..0x0E17FFFF) */
uint32_t gta4_register_com_method(const char *iface_name, const char *method_name, gta4_shim_fn fn);

/* Helper to build a guest COM vtable in the COM arena */
uint32_t gta4_com_build_vtable(const char *iface_name, const char *const *method_names,
                               const gta4_shim_fn *fns, uint32_t count);

/* Diagnostic helpers */
GTA4_COLD void gta4_dump_cpu(const CPU *c, const char *reason, uint32_t target_va);
GTA4_COLD void gta4_dispatch_dump_breadcrumbs(void *file_ptr);
void gta4_dispatch_dump_crash_info(int fd, const CPU *c);

#ifdef __cplusplus
}
#endif

#endif /* GTA4_RECOMP_DISPATCH_H */
