"""Exercise the lifter's register promotion on synthetic x86, without a PE."""
import os
from pathlib import Path
import struct
import subprocess
import tempfile

if __package__:
    from . import gta4_lift as lift
else:
    import gta4_lift as lift


# Initialise partial registers, carry the upper XMM lanes through MOVSS, and
# exercise PUSH ESP using its pre-decrement value. EBP selects the CMP result.
PREFIX = bytes.fromhex("""
    89c1 89cb b878563412 b4ab b26a 89c3 b92a000000 bf00030000
    54 5e 897720 be00020000 0f28c3 f30f10c2 0f1107 8906 39e8
""")
TARGET = 0x00D97C00
MARKER = "/* local guest registers */"


def sources(mode=True, caller=None):
    lf = lift.GTA4Lifter(None, 0x00D90000, 0x01AEB000)
    assert MARKER not in lf.lift_function(PREFIX + b"\xc3", 0x00D91000)
    lf.promote_registers = mode
    # After inlining, the caller's next guest access can fault before
    # another stack instruction. Both forms of near RET must publish ESP.
    for raw, delta in ((b"\xc3", 4), (b"\xf3\xc3", 4), (bytes.fromhex("c20400"), 8)):
        for prefix in (b"", PREFIX):
            body = lf.lift_function(prefix + raw, 0x00D91000)
            update = f"((volatile CPU *)c)->esp = c->esp + {delta}u; return;"
            assert (update in body) == (mode in lift.lift_inputs.ORDERED_MEMORY), body
    for raw in (b"\x89\xc8\xc3", PREFIX + bytes.fromhex("ffd0 ffd0 ffd0 c3")):
        assert MARKER not in lf.lift_function(raw, 0x00D91000)
    fp = lf.lift_function(PREFIX + bytes.fromhex("f30f59c1 c3"), 0x00D91000)
    precise = mode in lift.lift_inputs.PRECISE
    assert (MARKER in fp) == precise
    if precise:
        def leaf(raw):
            ins, *_ = lf.disasm_function_ir(bytes.fromhex(raw), TARGET)
            return lift.leaf_clobbers(TARGET, ins)

        assert leaf("b4ff 6689da f20f10c1 c9 c20800") == {
            "eax", "ebx", "edx", "esp", "ebp", "xmm[0]", "xmm[1]"}
        assert leaf("f20f1000 c3") == {"xmm[0]", "esp"}
        for raw in ("a5 c3", "f3a5 c3", "f7e1 c3", "e800000000 c3", "7500 c3", "cc c3"):
            assert leaf(raw) is None, raw
        # A discontinuity must invalidate a summary even without a branch.
        pair, *_ = lf.disasm_function_ir(bytes.fromhex("90 90 c3"), TARGET)
        assert lift.leaf_clobbers(TARGET, pair[::2]) is None
        # Model only the explicit outputs of the test callee below. It reads
        # ALL incoming registers in observe(), including those not reloaded.
        lf.register_clobbers[TARGET] = {"esp", "ebx", "ecx", "edi", "xmm[0]"}

    # ADC ebx, ecx consumes the callee's CF. Store all lanes, then RET 8.
    resume = bytes.fromhex("11cb 0f114710 c20800")
    cases = {
        "direct": b"\xe8" + resume,
        "indirect": bytes.fromhex("ff542418") + resume,  # call [esp+24]
        "tail": bytes.fromhex("ff642418"),              # jmp [esp+24]
        "conditional": bytes.fromhex("0f84 c3"),        # je external; ret
        "gap": b"",                                     # implicit dispatch_jmp
        "table": bytes.fromhex("ff642418 c3"),          # resolved switch + fallback
        "fail": bytes.fromhex("cd29"),
        "int3": b"\xcc",                                # no explicit C return
        "getpc": bytes.fromhex("e800000000 58 c3"),
        "loop": bytes.fromhex("42 49 75fc c3"),         # inc edx; dec ecx; jnz
        "repeat": bytes.fromhex("f3a4 89f0 c3"),        # rep movsb; mov eax,esi
    }
    generated = [lift.lift_inputs.chunk_header(mode, precise), f'void L_{TARGET:08X}(CPU *);']
    if mode in lift.lift_inputs.ORDERED_MEMORY:
        # PUSH EAX, POP [ESP+8], then two m64 loads at the end of the arena.
        cases["stack"] = bytes.fromhex("50 8f442408 bef80f0000 8906 f30f7e06 f30fe60e c3")
        # Both reads use EDI. The intervening store changes 9 to 1.
        cases["alias"] = bytes.fromhex("f30f5907 f30f111f f30f5807 f30f59c0 c3")
        # Unaligned overlapping MOVUPS, then reload SS and SD from the copy.
        cases["xmm"] = bytes.fromhex("0f106609 0f11660a f30f10460a f20f105e12 c3")
        for raw in ("3901", "8501", "0f4519"):  # dead CMP/TEST and CMOVNE
            code = lf.lift_function(bytes.fromhex(raw + " 39c0 c3"), TARGET)
            assert "rd32(" in code
    if mode in lift.lift_inputs.SCALAR_CHAINS:
        # A load of an independent lane may intervene. A use or write of
        # XMM0, a control edge, a call or a width change ends the chain.
        for middle, merged in (("f30f1016", True), ("0f28d0", False), ("0f28c2", False),
                               ("7504", False), ("ffd0", False), ("f20f58c1", False)):
            raw = bytes.fromhex(f"f30f59c1 {middle} f30f58c2 c3")
            code = lf.lift_function(PREFIX + raw, TARGET)
            assert ("gta4_sse_nan32" in code) == merged, middle
        # XMM4 produces a right operand. Require a full overwrite on both
        # paths, with no intervening use, including a use on just one arm.
        cases["right"] = bytes.fromhex("f30f59e5 f30f58f4 0f28e3 c3")
        for tail in ("c3", "7403 0f28fc 0f28e3 c3", "7403 0f28e3 c3", "f30f10e3 c3",
                     "ffd0 0f28e3 c3", "0f5afc 0f28e3 c3"):
            raw = bytes.fromhex(f"f30f59e5 f30f58f4 {tail}")
            assert "gta4_sse_nan32" not in lf.lift_function(PREFIX + raw, TARGET)
        cases["both"] = bytes.fromhex("f30f59e5 f30f59f7 f30f58f4 7403 0f28d3 0f28e3 c3")
        cases["width"] = bytes.fromhex("f20f58e5 0f2ee6 0f94c0 0f28e3 c3")
    harness = ['#include "cpu.h"', f'#define TARGET 0x{TARGET:08X}u']
    for i, (name, suffix) in enumerate(cases.items()):
        va = 0x00D91000 + i * 0x100
        pc = va + len(PREFIX)
        if name in ("direct", "conditional"):
            n = 1 if name == "direct" else 2
            suffix = suffix[:n] + struct.pack("<i", TARGET - pc - n - 4) + suffix[n:]
        ins, end, labels, tables = lf.disasm_function_ir(PREFIX + suffix, va)
        if name == "table":
            labels.add(pc + 4)
            tables[pc] = [pc + 4, TARGET]
        elif name == "loop":
            # Place the loop before the true entry, as in non-contiguous CFGs.
            ins = ins[-4:] + ins[:-4]
        body = lf.emit_function_ir(va, end, ins, labels, tables)
        assert MARKER in body and "RECOMP_TODO" not in body, body
        assert ("__builtin_assume_separate_storage(c, _gta4_m);" in body) == (mode in lift.lift_inputs.SEPARATE)
        if name == "direct":
            assert "gta4_local_push32(" in body and "gta4_local_pop32(" in body, body
            body, count, *_ = lift.devirtualize_chunk_text(body, {TARGET})
            assert count == 1, body
            if precise:
                # The subsequent ADC is an independent full-state barrier.
                after = body.split(f"L_{TARGET:08X}(c);")[1].split("_fl = gta4_get_flags(c);")[0]
                assert "_r_eax = c->eax;" not in after and "_r_ebx = c->ebx;" in after
                assert "gta4_put_flags(" in body
        if name == "stack":
            assert "rdxm(" not in body and body.count("rd64(") == 2
            assert "((volatile CPU *)c)->esp = _r_esp;" in body
        if name in ("right", "both"):
            assert body.count("GTA4_UNLIKELY(isnan(") == 1
            assert body.count("gta4_sse_nan32") == (2 if name == "right" else 3)
        if name == "width":
            assert "gta4_sse_addsd(" in body
        if name == "alias":
            assert body.count("gta4_sse_nan32") == (3 if mode in lift.lift_inputs.SCALAR_CHAINS else 0)
        generated.append(body)
        harness.extend([f'void L_{va:08X}(CPU *);', f'#define test_{name} L_{va:08X}',
                        f'#define pc_{name} 0x{pc:08X}u'])
    if caller is not None:
        shared_calls(generated, harness, resume, mode, caller)
    return "\n".join(generated), "\n".join(harness) + HARNESS


def shared_calls(generated, harness, resume, selected, va):
    # Spill in the callee or exceed 32 calls. Overwrite an argument, leave ST0 live,
    # then take either the short exit or an opaque call with a live carry.
    target, count = (0x010BFF30, 5) if va == lift.SUPPORT else (TARGET + 0x100, 37)
    child = bytes.fromhex("d9442404 8b0424 89442404 894724 8b06 c20400")
    if va == lift.SUPPORT:
        # Save EBP and ESI across a chain with a live carry and XMM6.
        child = bytes.fromhex("55 89e5 56 f30f59f3 f30f58f3 5e 5d") + child
        harness.append("#define test_spill 1")
    raw = bytearray(PREFIX)
    for i in range(count):
        raw += bytes.fromhex("680000803f e8")
        pc = va + len(raw) + 4
        raw += struct.pack("<i", target - pc) + bytes.fromhex("d95f28")
        if not i:
            first = pc
            raw += bytes.fromhex("0f85 00000000")
            jump = len(raw)
    after = va + len(raw) + 4
    raw += bytes.fromhex("ff542418") + resume
    struct.pack_into("<i", raw, jump - 4, len(raw) - jump)
    raw += b"\xc3"
    lf = lift.GTA4Lifter(None, 0x00D90000, 0x01AEB000)
    ir = {va: lf.disasm_function_ir(bytes(raw), va), target: lf.disasm_function_ir(child, target)}
    # Prepare two callers together. One shared target is eligible for just
    # one caller (the whitelist in SUPPORT and the stack in SIMPLEX).
    other = lift.SIMPLEX if va == lift.SUPPORT else lift.SUPPORT
    small = 0x00D9E020 if other == lift.SUPPORT else 0x00D965B0
    calls = (b"\xe8" + struct.pack("<i", target - other - 5)
             + b"\xe8" + struct.pack("<i", small - other - 10) + b"\xc3")
    ir[other] = lf.disasm_function_ir(calls, other)
    ir[small] = lf.disasm_function_ir(bytes.fromhex("8b06 c3"), small)
    for mode in ("precise-separate", selected):
        lf.promote_registers = mode
        _, live, *_ = lift.solve_interproc_eflags(lf, ir, {va, other}, set())
        ins, end, labels, tables = ir[va]
        body = lf.emit_function_ir(va, end, ins, labels, tables, live[va])
        body, remaining, *_ = lift.devirtualize_chunk_text(body, ir)
        assert remaining == (0 if mode == selected else count)
    stat = "support_calls" if va == lift.SUPPORT else "simplex_calls"
    assert lf.register_stats[stat] == count and MARKER in body
    if va == lift.SUPPORT:
        assert body.count("gta4_sse_nan32") == 2 * count
    generated.append(body)
    harness.extend([f"void L_{va:08X}(CPU *);", f"#define test_group L_{va:08X}",
                    f"#define first_pc {first}u", f"#define last_pc {pc}u", f"#define callback_pc {after}u"])
    assert set(lf.shared_leaves) == {(va, target), (other, small)}
    # A callback in the callee invalidates the previously prepared body.
    ir[target] = lf.disasm_function_ir(bytes.fromhex("ffd0 c20400"), target)
    lift.solve_interproc_eflags(lf, ir, {va, other}, set())
    assert set(lf.shared_leaves) == {(other, small)}


HARNESS = r"""
#include <assert.h>
#include <setjmp.h>

static CPU cpu;
static uint8_t mem[4096];
uint8_t *g_gta4_mem_base = mem;
uint32_t g_image_delta;
static jmp_buf env;
static uint32_t return_pc;
static int visits, misses, unwind;
enum { ESP = 0x800, VALUE = 0x1234ab78 };

static void reset(uint32_t pc) {
    memset(&cpu, 0, sizeof(cpu));
    memset(mem, 0, sizeof(mem));
    cpu.esp = ESP;
    cpu.ebp = VALUE;
    cpu.edx = 0x76543210;
    cpu.xmm[3] = (XMM){ .f32 = {1,2,3,4} };
    cpu.xmm[2].f32[0] = 9;
    wr32(ESP + 24, TARGET);
    return_pc = pc;
    visits = misses = unwind = 0;
}

static void observe(CPU *c) {
    ++visits;
    assert(c == &cpu && visits == 1);
    assert(c->esp == ESP - (return_pc ? 4 : 0));
    if (return_pc) assert(rd32(c->esp) == return_pc);
    assert(c->eax == VALUE && c->ebx == VALUE && c->ecx == 42 && c->edx == 0x7654326a);
    assert(c->esi == 0x200 && c->edi == 0x300 && c->zf && !c->cf && c->pf);
    XMM x = { .f32 = {9,2,3,4} };
    assert(!memcmp(&c->xmm[0], &x, 16) && !memcmp(mem + 0x300, &x, 16));
    assert(rd32(0x200) == VALUE && rd32(0x320) == ESP);
}

void L_00D97C00(CPU *c) {
    observe(c);
    if (unwind) longjmp(env, 1);
    c->ebx = 5; c->ecx = 6; c->cf = 1;
    c->edi = 0x400;
    c->xmm[0] = (XMM){ .f32 = {5,6,7,8} };
    c->esp += 4;
}
void dispatch(CPU *c, uint32_t va) { assert(va == TARGET); L_00D97C00(c); }
void dispatch_jmp(CPU *c, uint32_t va) { assert(va == pc_gap); L_00D97C00(c); }
void gta4_dispatch_ic_slow(CPU *c, uint32_t va, gta4_ic_slot_t *slot) {
    ++misses;
    assert(va == TARGET && misses == 1);
    *slot = (gta4_ic_slot_t){va, L_00D97C00};
    slot->fn(c);
}
void gta4_fastfail(CPU *c, uint32_t code) {
    observe(c);
    assert(code == 42);
    longjmp(env, 1);
}

static void returned(void) {
    assert(visits == 1 && cpu.ebx == 12 && cpu.esp == ESP + 12);
    XMM x = { .f32 = {5,6,7,8} };
    assert(!memcmp(mem + 0x410, &x, 16) && !memcmp(&cpu.xmm[0], &x, 16));
}

int main(void) {
#ifdef test_group
    reset(callback_pc);
    test_group(&cpu);
    returned();
    assert(misses == 1 && rd32(0x324) == last_pc && rdss(0x328) == 1 && !cpu.fpu_top);
#ifdef test_spill
    assert(rd32(ESP - 12) == VALUE && rd32(ESP - 16) == 0x200);
    assert(cpu.xmm[6].f32[0] == 5);
#endif
    reset(callback_pc);
    unwind = 1;
    if (!setjmp(env)) { test_group(&cpu); abort(); }
    assert(visits == 1 && cpu.esp == ESP - 4 && cpu.eax == VALUE);
    reset(0);
    cpu.ebp++;
    test_group(&cpu);
    assert(!visits && cpu.esp == ESP + 4 && cpu.cf && rd32(0x324) == first_pc);
    assert(rd32(ESP - 4) == first_pc && rdss(0x328) == 1 && !cpu.fpu_top);
#endif
    reset(pc_direct + 5);
    test_direct(&cpu);
    returned();
    reset(pc_indirect + 4);
    for (int i = 0; i < 2; ++i) {
        visits = 0; cpu.esp = ESP;
        test_indirect(&cpu);
        returned();
        assert(misses == 1);  /* second call hits the same CPU's inline cache */
    }
    gta4_lifted_fn tails[] = {test_conditional, test_tail, test_gap, test_table};
    for (size_t i = 0; i < sizeof(tails) / sizeof(*tails); ++i) {
        reset(0);
        tails[i](&cpu);
        assert(visits == 1 && cpu.ebx == 5 && cpu.cf && cpu.esp == ESP + 4);
        assert(cpu.xmm[0].f32[3] == 8);
    }
    reset(0);
    wr32(ESP + 24, pc_table + 4);
    test_table(&cpu);
    assert(!visits && cpu.ebx == VALUE && cpu.esp == ESP + 4);
    reset(0);
    wr32(ESP + 24, pc_gap);
    test_table(&cpu);
    assert(visits == 1 && cpu.ebx == 5 && cpu.esp == ESP + 4);
    reset(0);
    cpu.ebp++;
    test_conditional(&cpu);
    assert(!visits && cpu.ebx == VALUE && cpu.cf && cpu.esp == ESP + 4);
    reset(pc_direct + 5);
    unwind = 1;
    if (!setjmp(env)) { test_direct(&cpu); abort(); }
    assert(visits == 1 && cpu.esp == ESP - 4 && cpu.eax == VALUE);
    reset(0);
    if (!setjmp(env)) { test_fail(&cpu); abort(); }
    assert(visits == 1 && cpu.esp == ESP && cpu.eax == VALUE);
    reset(0);
    test_int3(&cpu);
    assert(!visits);
    observe(&cpu);
    reset(0);
    test_getpc(&cpu);
    assert(!visits && cpu.eax == pc_getpc + 5 && cpu.esp == ESP + 4);
    reset(0);
    test_loop(&cpu);
    assert(cpu.ecx == 0 && cpu.edx == 0x7654326a + 42 && cpu.zf);
    reset(0);
    test_repeat(&cpu);
    assert(cpu.ecx == 0 && cpu.eax == 0x200 + 42 && cpu.edi == 0x300 + 42);
    assert(!memcmp(mem + 0x200, mem + 0x300, 42));
#ifdef test_right
    /* Both NaNs favor the left. Otherwise preserve an invalid 0 * infinity. */
    for (unsigned i = 0; i < 4; ++i) {
        reset(0);
        cpu.xmm[4].u32[0] = (i & 1) ? 0x7f800123 : 0;
        cpu.xmm[5].u32[0] = 0x7f800000;
        cpu.xmm[6].u32[0] = (i & 1) ? 0xffc05678 : 0x3f800000;
        cpu.xmm[6].u32[3] = 0x7f800007;
        cpu.xmm[7].f32[0] = 1;
        if (i < 2) test_right(&cpu);
        else test_both(&cpu);
        assert(cpu.xmm[6].u32[0] == ((i & 1) ? 0xffc05678 : 0xffc00000));
        assert(cpu.xmm[6].u32[3] == 0x7f800007);
        assert(!memcmp(&cpu.xmm[4], &cpu.xmm[3], 16));
    }
    /* UCOMISS reads the low bits of the ADDSD result before MOVAPS.
     * The two double NaNs encode different finite floats there. */
    reset(0);
    cpu.xmm[4].u64[0] = UINT64_C(0x7ff800003f800000);
    cpu.xmm[5].u64[0] = UINT64_C(0x7ff0000040000000);
    cpu.xmm[6].f32[0] = 1;
    test_width(&cpu);
    assert((cpu.eax & 255) == 1);
#endif
#ifdef test_stack
    reset(0);
    test_stack(&cpu);
    assert(cpu.esp == ESP + 4 && rd32(ESP + 8) == VALUE && !rd32(ESP + 4));
    assert(cpu.xmm[0].u64[0] == VALUE && !cpu.xmm[0].u64[1]);
    assert(cpu.xmm[1].f64[0] == (double)VALUE && cpu.xmm[1].f64[1] == 0);
    reset(0);
    test_alias(&cpu);
    XMM product = { .f32 = {6724,2,3,4} };
    assert(!memcmp(&cpu.xmm[0], &product, sizeof product) && rdss(0x300) == 1.0f);
    reset(0);
    XMM packet = { .u32 = {0x7f800123, 0xffffffff, 0, 0x80000000} };
    memcpy(mem + 0x209, &packet, sizeof packet);
    test_xmm(&cpu);
    assert(!memcmp(mem + 0x20a, &packet, sizeof packet));
    assert(!memcmp(&cpu.xmm[4], &packet, sizeof packet));
    assert(cpu.xmm[0].u64[0] == 0x7f800123 && !cpu.xmm[0].u64[1]);
    assert(cpu.xmm[3].u64[0] == UINT64_C(0x8000000000000000) && !cpu.xmm[3].u64[1]);
#endif
    return 0;
}
"""


def run(mode=True):
    for caller in ((lift.SUPPORT, lift.SIMPLEX) if mode == "precise-contact" else (None,)):
        generated, harness = sources(mode, caller)
        check(generated, harness)


def check(generated, harness):
    with tempfile.TemporaryDirectory(prefix="gta4_registers_") as td:
        root = Path(td)
        (root / "gta4_lifted_decls.h").touch()
        (root / "generated.c").write_text(generated)
        (root / "test.c").write_text(harness)
        # Separate translation units keep the test callbacks opaque to LLVM.
        for opt in ("-O1", "-O2"):
            subprocess.run([os.environ.get("GTA4_CLANG", "clang"), "-std=c11", opt,
                            "-I", lift.REPO_ROOT / "runtime/core", "-Wframe-larger-than=4096",
                            "-Werror=frame-larger-than", "generated.c", "test.c", "-o", "test"],
                           cwd=root, check=True)
            subprocess.run([root / "test"], cwd=root, check=True, timeout=10)
    print("[OK] guest register promotion, calls, tails, unwind and helpers (-O1/-O2)")


if __name__ == "__main__":
    run()
    run("precise")
    run("precise-ordered")
    run("precise-chain")
    run("precise-separate")
    run("precise-contact")
