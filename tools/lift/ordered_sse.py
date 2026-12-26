"""Lower legacy two-operand XMM arithmetic, preserving source order."""

_OPS = {op + kind for op in ("add", "mul", "sub", "div")
        for kind in ("ss", "sd", "ps", "pd")}


def lower_sse(lifter, insn):
    name = insn.mnemonic
    if name not in _OPS:
        return None
    dst, src = insn.operands
    lhs = f"c->xmm[{lifter._xi(dst)}]"
    if name.endswith("ss"):
        lhs += ".f32[0]"
        rhs = lifter._ss(insn, src)
    elif name.endswith("sd"):
        lhs += ".f64[0]"
        rhs = lifter._sd(insn, src)
    else:
        rhs = lifter._xm(insn, src)
    return [f"{lhs} = gta4_sse_{name}({lhs}, {rhs});"]
