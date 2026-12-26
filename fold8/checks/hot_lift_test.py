"""Synthetic guardrails for local transfers. No CE, NDK or generated files required."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from hot_lift import HEADER, ce, hot
import hot_stage


def statement(code, mnemonic="mov"):
    return f"    {code} /* 01153270: {mnemonic} test */"


def function(lines, va="01153270"):
    return "\n".join([f"void L_{va}(CPU * __restrict c)", "{",
                      "    uint8_t * const _gta4_m = g_gta4_mem_base;", *lines, "}"])


MOVES = [
    statement("c->eax = (uint32_t)(c->ecx);"),
    statement("c->edx = (uint32_t)((c->eax + 0x00000001u));", "lea"),
    statement("sse_load_ss(&c->xmm[0], rdss((c->eax)));", "movss"),
    statement("c->xmm[1].f32[0] = c->xmm[0].f32[0];", "movss"),
    statement("wrss((c->edx), c->xmm[1].f32[0]);", "movss"),
    statement("sse_load_ss(&c->xmm[2], rdss((c->eax)));", "movss"),
    statement("c->xmm[3] = c->xmm[2];", "movaps"),
    statement("wrxm((c->esp), c->xmm[3]);", "movups"),
    statement("c->ebp = (uint32_t)(rd32((c->edx)));"),
]


class HotLiftTest(unittest.TestCase):
    def test_require_the_reviewed_input_once(self):
        body = function(MOVES)
        addresses = {"01153270"}
        with self.assertRaisesRegex(ValueError, "unreviewed"):
            hot_stage.stage_chunk(body, addresses)
        fake_hash = hashlib.sha256(body.encode()).hexdigest()
        with patch.dict(hot_stage.REVIEWED, {"01153270": fake_hash}):
            staged = hot_stage.stage_chunk(body, addresses)
            self.assertEqual(staged, hot.localize_hot_chunk(body))
            for bad in (staged, body.replace("ecx", "ebx"), body+"\n"+body, ""):
                with self.assertRaises(ValueError):
                    hot_stage.stage_chunk(bad, addresses)
            with self.assertRaises(ValueError):
                hot_stage.stage_chunk(body, set())
            with patch.object(hot_stage, "localize_hot_chunk", lambda src: src):
                with self.assertRaisesRegex(ValueError, "unstable"):
                    hot_stage.stage_chunk(body, addresses)

    def test_only_one_reviewed_function_and_no_rewriting_twice(self):
        other = function(MOVES, "00D91000")
        a = function(MOVES)
        b = hot.localize_hot_chunk(a)
        self.assertNotEqual(a, b)
        self.assertEqual(hot.localize_hot_chunk(b), b)
        self.assertEqual(hot.localize_hot_chunk(other+"\n"+a), other+"\n"+b)
        self.assertNotIn("c->ecx = ", b)
        self.assertIn("c->xmm[0] = _hr_xmm0;", b)
        self.assertLess(b.index("wrss("), b.index("sse_load_ss(&_hr_xmm2"))

    def test_control_and_unknown_code_are_barriers(self):
        for stop in ["L_01153280:", "    goto L_01153280;", "    return;",
                     statement("call(c);", "call"), statement("c->eax = unknown(c);"),
                     statement("c->eax = (uint32_t)(c->cf);"),
                     statement("c->eax = (uint32_t)(R);"), statement("c->eax += 1;"),
                     statement("c->eax = (uint32_t)(FS_RD32(c, (0x1234u)));"),
                     statement("c->xmm[1].f32[0] *= c->xmm[0].f32[0];", "mulss"),
                     statement("atomic_xchg32(c->eax, c->edx);", "xchg")]:
            with self.subTest(stop=stop):
                src = function([*MOVES[:2], stop, *MOVES[-2:]])
                self.assertEqual(hot.localize_hot_chunk(src), src)
                src = function([*MOVES, stop, *MOVES])
                out = hot.localize_hot_chunk(src)
                self.assertEqual(out.count("/* Fold8 local transfers */"), 2)
                self.assertIn("\n    }\n"+stop+"\n    {", out)

    @unittest.skipUnless(shutil.which("clang"), "host clang required")
    def test_two_cpu_contexts_overlapping_guest_transfers(self):
        # The producer and consumer share the same guest bytes. A mutex
        # handoff keeps the test free of host data races, as in Win32 waits.
        src = HEADER + hot.localize_hot_chunk(function(MOVES)) + r"""
#include <pthread.h>
#include <assert.h>
static unsigned char data[256], expected[256];
uint8_t *g_gta4_mem_base = data;
static CPU states[2], refs[2];
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t cv = PTHREAD_COND_INITIALIZER;
static unsigned turn;
static void *run(void *arg) {
    unsigned id = (unsigned)(uintptr_t)arg;
    CPU *c = &states[id], *r = &refs[id];
    for (unsigned i = 0; i < 128; ++i) {
        pthread_mutex_lock(&lock);
        while (turn != id) pthread_cond_wait(&cv, &lock);
        uint32_t src = i % 16 + id;
        if (!id) {
            uint32_t patterns[] = {0x7f800123u, 0xffc54321u, 0x80000000u, 0x00000001u};
            memcpy(data+src, &patterns[i%4], 4);
            memcpy(expected+src, &patterns[i%4], 4);
        }
        c->ecx = r->ecx = src;
        c->esp = r->esp = 129 + id;
        r->eax = src;
        r->edx = src+1;
        r->xmm[0] = (XMM){0};
        memcpy(&r->xmm[0], expected+src, 4);
        memcpy(&r->xmm[1], expected+src, 4);
        memmove(expected+src+1, expected+src, 4);
        r->xmm[2] = (XMM){0};
        memcpy(&r->xmm[2], expected+src, 4);
        r->xmm[3] = r->xmm[2];
        memcpy(expected+r->esp, &r->xmm[3], 16);
        memcpy(&r->ebp, expected+src+1, 4);
        L_01153270(c);
        assert(!memcmp(c, r, sizeof(CPU)) && !memcmp(data, expected, sizeof(data)));
        turn ^= 1;
        pthread_cond_signal(&cv);
        pthread_mutex_unlock(&lock);
    }
    return NULL;
}
int main(void) {
    pthread_t pair[2];
    memset(states, 0xa5, sizeof(states));
    memcpy(refs, states, sizeof(states));
    for (uintptr_t i=0; i<2; ++i)
        assert(!pthread_create(&pair[i], NULL, run, (void*)i));
    for (int i=0; i<2; ++i) assert(!pthread_join(pair[i], NULL));
}
"""
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work) / "moves"
            subprocess.run(["clang", "-O2", "-std=c11", "-pthread", "-fsanitize=address,undefined",
                            "-fno-sanitize-recover=all", "-I", ce.ROOT / "runtime/core",
                            "-x", "c", "-", "-o", exe], input=src, text=True, check=True)
            subprocess.run([exe], check=True, timeout=15)


if __name__ == "__main__":
    unittest.main()
