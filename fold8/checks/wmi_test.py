"""Reproduce the CE WMI error path without Windows, Android or game data."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


@unittest.skipUnless(shutil.which("clang"), "requires clang")
class WmiStack(unittest.TestCase):
    def test_missing_property_returns_once(self):
        root = Path(__file__).resolve().parents[2]
        source = (root / "runtime/win32/misc_win32_shim.c").read_text()
        start = source.index("static void wbem_classobj_get(")
        end = source.index("\n}", start) + 2
        code = r'''
#include <stdio.h>
#include <string.h>
#include <strings.h>
#include <unistd.h>
#include "runtime/core/dispatch.h"
#include "runtime/host/fold8_host.h"
#include "runtime/win32/win32_common.h"
static unsigned char guest[1024];
uint8_t *g_gta4_mem_base = guest;
static uint32_t bstr_alloc_from_utf8(const char *s) { return 0; }
#define gta4_read_wstr_utf8(addr, dst, size) snprintf(dst, size, "MissingProperty")
''' + source[start:end] + r'''
int main(void) {
    CPU cpu = {0};
    cpu.esp = 64;
    wr32(68, 128);
    wr32(72, 256);
    wr32(80, 320);
    wbem_classobj_get(&cpu);
    return cpu.esp != 64 + 7 * 4 || cpu.eax != 0x80041002u;
}
'''
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work) / "wmi"
            subprocess.run(["clang", "-x", "c", "-DGTA4_FOLD8_CE", "-I", root,
                            "-", "-o", exe], input=code, text=True, check=True)
            subprocess.run([exe], check=True)
