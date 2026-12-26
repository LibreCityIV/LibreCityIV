"""Compile the register pass's actual flag expressions against cpu.h."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools.lift import registers


HARNESS = r"""
#include "lifted_flags.h"
#include <stdio.h>

static CPU original, committed;
static unsigned long checks;

static gta4_flags begin(CPU *c, unsigned seed) {
    c->cf = seed & 1; c->zf = (seed >> 1) & 1;
    c->sf = (seed >> 2) & 1; c->of = (seed >> 3) & 1;
    c->pf = (seed >> 4) & 1; c->af = (seed >> 5) & 1; c->df = (seed >> 6) & 1;
    gta4_flags f = gta4_get_flags(c);
    // Alternate raw PF and a pending result with the same parity.
    if (seed & 128) f.pf = (UINT64_C(1) << 32) | (c->pf ? 0xdeadbea5u : 0xdeadbe01u);
    return f;
}

static void check(const char *op, gta4_flags f, uint32_t x, uint32_t y,
                  unsigned a, unsigned b, int sz, unsigned seed) {
    CPU *c = &original, *d = &committed;
    d->cf = d->zf = d->sf = d->of = d->pf = d->af = d->df = 42;
    gta4_put_flags(d, f);
    ++checks;
    if (x != y || c->pf != gta4_get_pf(f) || c->cf != d->cf || c->zf != d->zf ||
        c->sf != d->sf || c->of != d->of || c->pf != d->pf || c->af != d->af || c->df != d->df) {
        fprintf(stderr, "%s a=%08x b=%08x width=%d seed=%u\n", op, a, b, sz, seed);
        abort();
    }
}

static void run(uint32_t a, uint32_t b, int sz, unsigned seed) {
    CPU *c = &original;
    gta4_flags _fl;
    uint32_t lhs, rhs;
    /* INTEGER */
}

int main(void) {
    static const uint32_t edge[] = {
        0, 1, 15, 16, 0x7f, 0x80, 0xff, 0x100, 0x7fff, 0x8000, 0xffff, 0x10000,
        0x7fffffff, 0x80000000, 0xfffffffe, 0xffffffff, 0xa5a55a5a
    };
    CPU *c = &original;
    for (unsigned i = 0; i < 65536; i++)
        run(i >> 8, i & 255, 1, i & 255);
    for (int sz = 1; sz <= 4; sz *= 2)
        for (unsigned a = 0; a < sizeof(edge)/sizeof(*edge); ++a)
            for (unsigned b = 0; b < sizeof(edge)/sizeof(*edge); ++b)
                for (unsigned seed = 0; seed < 256; ++seed)
                    run(edge[a], edge[b], sz, seed);
    uint32_t r = 4373;
    for (unsigned i = 0; i < 32768; ++i) {
        uint32_t a = r = r * 1664525u + 1013904223u;
        uint32_t b = r = r * 1664525u + 1013904223u;
        run(a, b, i & 1 ? 2 : 4, i & 255);
    }
    // Independent parity over every low byte, including arbitrary high bits.
    for (unsigned v = 0; v < 256; ++v) {
        unsigned even = 1;
        for (unsigned k = 0; k < 8; ++k) even ^= (v >> k) & 1;
        gta4_flags _fl = begin(c, v);
        gta4_flag_logic(&_fl, GF_ALL, 0x87654300u | v, 4);
        if (gta4_get_pf(_fl) != even) abort();
        /* ASSIGN */
        if (gta4_get_pf(_fl) != !even) abort();
    }
    const double vals[] = {0, -0.0, -1, 1, INFINITY, -INFINITY, NAN, -NAN};
    for (unsigned i = 0; i < 8; ++i)
        for (unsigned j = 0; j < 8; ++j)
            for (unsigned seed = 0; seed < 256; ++seed) {
                gta4_flags _fl = begin(c, seed);
                sse_compare(c, vals[i], vals[j]);
                /* COMPARE */
                check("sse_compare", _fl, 0, 0, i, j, 8, seed);
            }
    printf("%lu flag comparisons passed\n", checks);
}
"""


def lower(statement):
    plan = registers.RegisterPlan(local_flags=True)
    lines = plan.instruction([statement], boundary=False)
    if not lines or plan.used != {"flags"}:
        raise ValueError(f"expected local flags for {statement}")
    return lines[0]


def source():
    cases = []
    for op in sorted(registers._LOCAL_FLAGS):
        args = "a, b, sz" if op.startswith(("flags_add", "flags_sub")) else "a, sz"
        expr = f"{op}(c, {args})"
        cases.extend(("_fl = begin(c, seed);", f"lhs = {expr};", lower(f"rhs = {expr};"),
                      f'check("{op}", _fl, lhs, rhs, a, b, sz, seed);'))
    return (HARNESS.replace("/* INTEGER */", "\n".join(cases))
            .replace("/* ASSIGN */", lower("c->pf = (c->pf == 0);"))
            .replace("/* COMPARE */", lower("sse_compare(c, vals[i], vals[j]);")))


class LocalFlags(unittest.TestCase):
    def test_helpers(self):
        self.assertEqual(len(registers._LOCAL_FLAGS), 19)
        with tempfile.TemporaryDirectory() as work:
            probe = Path(work) / "flags"
            for opt in ("-O0", "-O2"):
                subprocess.run(["cc", "-std=c11", opt, "-I", ROOT / "runtime/core",
                                "-x", "c", "-", "-o", probe, "-lm"],
                               input=source(), text=True, check=True)
                subprocess.run([probe], check=True)

    def test_barriers(self):
        plan = registers.RegisterPlan(local_flags=True)
        plan.instruction(["c->eax = c->ebx + c->ecx + c->pf;"], boundary=False)
        for helper in ("flags_adc", "eflags_pack", "do_sahf", "unknown"):
            self.assertIsNone(plan.instruction([f"{helper}(c);"], boundary=False))
        _, save, load = plan.transfers({"eax"})
        self.assertEqual(load, ["    _r_eax = c->eax;", "    _fl = gta4_get_flags(c);"])
        self.assertEqual(save, plan.transfers()[1])

    def test_selective_reload(self):
        try:
            import capstone
        except ModuleNotFoundError:
            self.skipTest("Capstone is needed to decode synthetic leaf functions")
        decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
        decoder.detail = True

        def leaf(code):
            return registers.leaf_clobbers(0, list(decoder.disasm(bytes.fromhex(code), 0)))

        # AH, BL and DL alias full GPRs. LEAVE also writes EBP and ESP.
        # Register MOVSD is allowed, but string MOVSD updates ESI and EDI.
        self.assertEqual(leaf("88dc 0fb7f0 88148f f20f10c8 c9 c20400"),
                         {"eax", "ebx", "esi", "edx", "xmm[0]", "xmm[1]", "ebp", "esp"})
        for code in ("a5 c3", "ad c3", "60 c3", "dfe0 c3", "e800000000 c3", "742a c3"):
            self.assertIsNone(leaf(code), code)


if __name__ == "__main__":
    unittest.main()
