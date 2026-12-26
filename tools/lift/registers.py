"""Allocate guest registers while lowering instructions to C.

pcrecomp exposes operands as C lvalues. Bind those tokens before formatting
labels, disassembly comments and direct calls. Never parse a completed chunk.
"""
import re

_GPR = "eax ecx edx ebx esp ebp esi edi".split()
_FIELDS = {name: ("uint32_t", "_r_" + name) for name in _GPR}
_FIELDS.update({f"xmm[{i}]": ("XMM", f"_r_xmm{i}") for i in range(8)})

# Helpers with an implicit CPU* whose only effects are on EFLAGS or x87.
# Unrecognised CPU uses take the same slow path as a guest call.
_OTHER_STATE = frozenset("""
    flags_logic32 flags_logic8 flags_sub32 flags_add32 flags_inc32 flags_dec32
    flags_sub flags_add flags_logicz flags_incs flags_decs flags_logic_zf
    flags_logic_cf_zf flags_logic_zsf flags_sub_zf flags_sub_cf_zf
    flags_sub_no_pf flags_add_zf flags_add_no_pf flags_inc_no_pf flags_dec_no_pf
    flags_inc_zf flags_dec_zf flags_inc_sf flags_dec_sf flags_adc flags_sbb
    op_shl op_shr op_sar op_rol op_ror op_shld op_shrd op_bsf op_bsr
    op_bittest op_rcl op_rcr eflags_pack eflags_unpack do_sahf sse_compare
    fst fpop fpush fcompare fcompare_eflags
""".split())
_TOKEN = re.compile(r"\bc->(xmm\[[0-7]\]|\w+)|\b(\w+)\(c\b(?!->)|\bc\b(?!->)")
_FLAGS = frozenset("cf zf sf of pf af df".split())
_LOCAL_FLAGS = {
    "flags_sub": "arith(&_fl, 1, GF_ALL",
    "flags_sub_zf": "arith(&_fl, 1, GF_Z",
    "flags_sub_cf_zf": "arith(&_fl, 1, GF_CZ",
    "flags_sub_no_pf": "arith(&_fl, 1, GF_FAST",
    "flags_add": "arith(&_fl, 0, GF_ALL",
    "flags_add_zf": "arith(&_fl, 0, GF_Z",
    "flags_add_no_pf": "arith(&_fl, 0, GF_FAST",
    "flags_logicz": "logic(&_fl, GF_ALL",
    "flags_logic_zf": "logic(&_fl, GF_Z",
    "flags_logic_cf_zf": "logic(&_fl, GF_CZ",
    "flags_logic_zsf": "logic(&_fl, GF_FAST",
}
for _op, _dec in (("inc", 0), ("dec", 1)):
    for _suffix, _mask in (("s", "GF_ALL"), ("_no_pf", "GF_FAST"), ("_zf", "GF_Z"), ("_sf", "GF_S")):
        _LOCAL_FLAGS[f"flags_{_op}{_suffix}"] = f"step(&_fl, {_dec}, {_mask}"
_FP_COMMUTATIVE = frozenset(op + width for op in ("add", "mul")
                            for width in ("ss", "sd", "ps", "pd"))


def skip_reason(insns, *, experimental_fp=False, ordered_sse=False):
    """Keep short routines and NaN-sensitive FP kernels on the old backend.

    The latter include matrix products where Clang can swap operands and
    change which NaN survives. Branching FP code still needs special-value
    testing. This is an experimental pass, not a proof of FP equivalence.
    """
    if len(insns) < 16:
        return "short"
    if not ordered_sse and any(ins.mnemonic in _FP_COMMUTATIVE for ins in insns):
        if not experimental_fp or not any(ins.mnemonic.startswith(("j", "loop")) for ins in insns):
            return "fp"
    return None


class RegisterPlan:
    """One local per referenced GPR or full XMM, shared by all internal edges."""

    def __init__(self, *, local_flags=False):
        self.used = set()
        self.barriers = 0
        self.local_flags = local_flags

    def worthwhile(self, count):
        # Bound both the density and total number of full synchronizations.
        # Large call sequences otherwise expand despite passing the ratio.
        return bool(self.used) and self.barriers <= 32 and 6 * self.barriers <= count

    def instruction(self, lines, *, boundary):
        """Return lowered lines, or None to execute the whole instruction on CPU.

        This keeps a call's target evaluation, guest push and dispatch together.
        In particular, never reload between a tail call and its return.
        """
        if boundary or any("return;" in line or "RECOMP_TODO" in line for line in lines):
            self.barriers += 1
            return None

        touched = set()
        unknown = False

        def bind(m):
            nonlocal unknown
            field, helper = m.groups()
            if field in _FIELDS:
                touched.add(field)
                return _FIELDS[field][1]
            if helper in ("push32", "pop32"):
                touched.add("esp")
                return f"gta4_local_{helper}(_gta4_m, STACK_BASE(c), &_r_esp"
            if self.local_flags:
                if field in _FLAGS:
                    touched.add("flags")
                    if field == "pf" and not re.match(r"\s*=(?!=)", m.string[m.end():]):
                        return "gta4_get_pf(_fl)"
                    return "_fl." + field
                if helper in _LOCAL_FLAGS or helper == "sse_compare":
                    touched.add("flags")
                    if helper == "sse_compare":
                        return "gta4_local_sse_compare(&_fl"
                    return "gta4_flag_" + _LOCAL_FLAGS[helper]
                if helper not in ("fst", "fpush", "fpop", "fcompare"):
                    unknown = True
                return m[0]
            if field not in _FLAGS and helper not in _OTHER_STATE:
                unknown = True
            return m[0]

        result = [_TOKEN.sub(bind, line) for line in lines]
        if unknown:
            self.barriers += 1
            return None
        self.used.update(touched)
        return result

    def transfers(self, clobbers=None):
        init = ["    /* local guest registers */"]
        save, load = [], []
        for field, (ctype, name) in _FIELDS.items():
            if field in self.used:
                init.append(f"    {ctype} {name} = c->{field};")
                save.append(f"    c->{field} = {name};")
                if clobbers is None or field in clobbers:
                    load.append(f"    {name} = c->{field};")
        if "flags" in self.used:
            init.append("    gta4_flags _fl = gta4_get_flags(c);")
            save.append("    gta4_put_flags(c, _fl);")
            load.append("    _fl = gta4_get_flags(c);")
        return init, save, load


# Straight-line leaf calls only. All possible GPR/XMM outputs for these
# opcodes are either explicit register operands or the implicit ESP. Even
# source registers are included, making this independent of Capstone's
# read/write annotations and of register allocation inside the callee.
_LEAF_OPS = frozenset("""
    mov movzx movsx lea push pop leave
    movaps movups movss movsd movd movq movdqa movdqu movapd movupd
    add sub inc dec neg not and or xor cmp test shl shr sar
    addss subss mulss divss sqrtss addps subps mulps divps sqrtps
    addsd subsd mulsd divsd sqrtsd addpd subpd mulpd divpd sqrtpd
    xorps xorpd andps andpd orps orpd andnps shufps cvtdq2ps cvtsi2ss
    comiss ucomiss comisd ucomisd fld fstp fst nop
""".split())
_PARENT = {r: name for name in _GPR for r in (name, name[1:])}
for _letter in "abcd":
    for _half in "lh":
        _PARENT[_letter + _half] = f"e{_letter}x"
_PARENT.update({f"xmm{i}": f"xmm[{i}]" for i in range(8)})


def leaf_clobbers(start, insns):
    """No calls, exceptions, external edges, string ops or unknown outputs."""
    from capstone.x86 import X86_OP_REG
    if not insns or len(insns) > 256 or insns[-1].mnemonic not in ("ret", "retn"):
        return None
    changed = {"esp"}
    pc = start
    for ins in insns:
        if ins.address != pc:
            return None
        pc += ins.size
        if ins is insns[-1]:
            break
        if ins.mnemonic not in _LEAF_OPS:
            return None
        if ins.mnemonic == "leave":
            changed.add("ebp")
        # String MOVSD has implicit ESI/EDI effects. Admit only SSE MOVSD.
        if ins.mnemonic == "movsd" and not any(
                op.type == X86_OP_REG and ins.reg_name(op.reg).startswith("xmm") for op in ins.operands):
            return None
        for op in ins.operands:
            if op.type == X86_OP_REG:
                parent = _PARENT.get(ins.reg_name(op.reg))
                if parent is None:
                    return None
                changed.add(parent)
    return frozenset(changed)
