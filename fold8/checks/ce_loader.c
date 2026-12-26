/* Exercise only the header checks of the unmodified PE loader. Stop before mapping. */
#include "dispatch.h"
#include "mem.h"
#include "pe_loader.h"
#include "tls_seh.h"
#include <stdio.h>
#include <stdlib.h>

static uint8_t sentinel;
uint8_t *g_gta4_mem_base = &sentinel;
uint32_t g_image_delta;
static int attempted_commit;

int gta4_mem_commit(uint32_t va, uint32_t size, int prot) {
    attempted_commit = 1;
    return -1;
}

int gta4_tls_register_pe_directory(uint32_t a, uint32_t b, uint32_t c, uint32_t d, uint32_t e) { abort(); }
int gta4_safeseh_register_table(const uint32_t *p, uint32_t n) { abort(); }
int gta4_resolve_import(const char *dll, const char *name, uint32_t *va) { abort(); }
size_t gta4_read_cstr(uint32_t va, char *s, size_t n) { abort(); }

int main(void) {
    uint8_t header[1024];
    if (fread(header, 1, sizeof(header), stdin) != sizeof(header)) return 2;
    int rc = gta4_pe_load_from_memory(header, sizeof(header), NULL);
    printf("rc=%d commit=%d\n", rc, attempted_commit);
    return 0;
}
