"""Lower legacy two-operand XMM arithmetic, preserving source order."""

import re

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


_XMM = re.compile(r"_r_xmm[0-7]\b")
_SCALAR = re.compile(r"(?P<dst>(?P<reg>_r_xmm[0-7])\.f(?P<bits>32|64)\[0\]) = "
                     r"gta4_sse_(?P<op>add|sub|mul|div)s[sd]\((?P=dst), (?P<src>[^;]+)\);")
_OP = {"add": "+", "sub": "-", "mul": "*", "div": "/"}


def lower_scalar_chains(group, offset):
    """Share the NaN check along one accumulator within a local-register block.

    Every operation still executes at its original width and position. Once the
    left operand is NaN, all four SSE operations keep its quieted payload. If
    the final result is NaN, select the *first* such step using captured values.
    No guest operand or floating-point arithmetic is replayed.
    """
    runs, active = [], {}
    for pos, lines in enumerate(group):
        text = " ".join(lines)
        if "goto " in text or "return" in text:
            active.clear()
            continue
        match = _SCALAR.fullmatch(text)
        if match and match["reg"] in match["src"] and match["src"] != match["dst"]:
            match = None
        dst = match["reg"] if match else None
        for reg in _XMM.findall(text):
            if reg != dst:  # Includes other lanes and reads as a right operand.
                active.pop(reg, None)
        if match:
            run = active.get(dst)
            if (not run or run[0][1]["bits"] != match["bits"]
                    or len(run) == 4 or pos - run[0][0] > 20):
                active[dst] = run = []
                runs.append(run)
            run.append((pos, match))

    saved = 0
    for run in runs:
        if len(run) < 2:
            continue
        saved += len(run) - 1
        first, head = run[0]
        ctype = "float" if head["bits"] == "32" else "double"
        prev, fix = f"_lhs{offset + first}", None
        for pos, step in run:
            rhs, result = f"_rhs{offset + pos}", f"_result{offset + pos}"
            lines = []
            if pos == first:
                # The first declaration can follow a label in C11.
                lines.extend([";", f"{ctype} {prev} = {head['dst']};"])
            if step["src"] == step["dst"]:
                rhs = prev
            else:
                lines.append(f"{ctype} {rhs} = {step['src']};")
            # Keep each guest rounding step even on a host with FMA.
            lines.append(f'{ctype} {result}; {{ _Pragma("STDC FP_CONTRACT OFF") '
                         f"{result} = {prev} {_OP[step['op']]} {rhs}; }}")
            nan = f"gta4_sse_nan{head['bits']}({prev}, {rhs})"
            fix = f"(isnan({prev}) ? {fix} : {nan})" if fix else nan
            group[pos] = lines
            prev = result
        lines.append(f"{head['dst']} = GTA4_UNLIKELY(isnan({prev})) ? {fix} : {prev};")
    return saved
