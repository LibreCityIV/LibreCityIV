"""Lower legacy two-operand XMM arithmetic, preserving source order."""

import re
from typing import NamedTuple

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

_SOURCE = re.compile(r"(_r_xmm[0-7])\.f(32|64)\[0\]")
_REPLACE = re.compile(r"(?:sse_load_s[sd]\(&(_r_xmm[0-7]), |"
                      r"(_r_xmm[0-7])(?:\.v4u32)? = )([^;]+);")
_JUMP = re.compile(r"(if \([^;]+\) )?goto (L_[0-9A-F]{8});")
_CMP32 = re.compile(r"gta4_local_sse_compare\(&_fl, _r_xmm[0-7]\.f32\[0\], _r_xmm[0-7]\.f32\[0\]\);")
_DEAD = -1


class _Tree(NamedTuple):
    raw: str
    fix: str
    first: int
    count: int


def _scalar_trees(body):
    """Find each scalar's next use before lowering addresses into fast/slow paths.

    A missing entry requires exact bits. Otherwise (register, width) maps to
    its sole consumer, or _DEAD when an overwrite is certain on every path.
    No operand or fixup can cross a branch, label or CPU synchronization.
    """
    uses, labels, steps = {}, {}, []

    def forget(reg):
        uses.pop((reg, "32"), None)
        uses.pop((reg, "64"), None)

    for pos in reversed(range(len(body))):
        item = body[pos]
        if isinstance(item, str):
            text = item.strip()
            if text.endswith(":"):
                uses = {k: v for k, v in uses.items() if v == _DEAD}
                labels[text[:-1]] = set(uses)
                continue
        elif item[1] is None:  # CPU state is public at this instruction.
            uses.clear()
            continue
        else:
            text = " ".join(item[1])
        if "goto " in text or "return" in text:
            # Unknown or backward edges expose everything. A forward jump
            # carries only overwrites common to both successors.
            edge = _JUMP.fullmatch(text)
            if not edge or _XMM.search(text) or edge[2] not in labels:
                uses.clear()
                continue
            dead = labels[edge[2]]
            if edge[1]:
                dead = {k for k in dead if uses.get(k) == _DEAD}
            uses = dict.fromkeys(dead, _DEAD)
            continue
        if "_r_xmm" not in text:
            continue
        if _CMP32.fullmatch(text):
            # Comparing two SS values observes the NaN class only. The low
            # 32 bits of an SD NaN can represent any float, including finite.
            for reg in _XMM.findall(text):
                uses.pop((reg, "64"), None)
            continue
        step = _SCALAR.fullmatch(text)
        if step:
            source = _SOURCE.fullmatch(step["src"])
            if _XMM.search(step["src"]) and (not source or source[2] != step["bits"]):
                step = None
        if step:
            dst, bits = step["reg"], step["bits"]
            src = source[1] if source else None
            steps.append((pos, step, src, uses.get((dst, bits))))
            if src and src != dst:
                # The destination is replaced in place. A right operand
                # survives, so it needs an independent proof of overwrite.
                single = uses.get((src, bits)) == _DEAD
                forget(src)
                if single:
                    uses[src, bits] = pos
            forget(dst)
            uses[dst, bits] = pos
            continue
        overwrite = _REPLACE.fullmatch(text)
        if overwrite:
            reg = overwrite[1] or overwrite[2]
            uses[reg, "32"] = uses[reg, "64"] = _DEAD
            text = overwrite[3]
        for reg in _XMM.findall(text):
            forget(reg)
    return reversed(steps)


def lower_scalar_chains(body):
    """Keep ordered reads and per-operation rounding. Only a root checks NaN.

    A NaN propagates through all four operations. Repair the left subtree
    first if its result is NaN, then the right, otherwise the operation itself
    produced the Intel indefinite. No operation or guest read is repeated.
    """
    active, saved = {}, 0
    for pos, step, src, parent in _scalar_trees(body):
        dst, bits = step["reg"], step["bits"]
        left = active.pop(dst, None)
        right = active.pop(src, None) if src != dst else None
        children = [node for node in (left, right) if node]
        first = min([pos] + [node.first for node in children])
        count = 1 + sum(node.count for node in children)
        # Close a subtree at four operations. Two children can join at a root.
        child = parent is not None and parent != _DEAD and count < 4 and parent - first <= 20
        if parent != _DEAD and not child and not children:
            continue
        ctype = "float" if bits == "32" else "double"
        lhs = left.raw if left else f"_lhs{pos}"
        rhs = lhs if src == dst else right.raw if right else f"_rhs{pos}"
        lines = [";"]  # Legal after a label in C11.
        if not left:
            lines.append(f"{ctype} {lhs} = {step['dst']};")
        if src != dst and not right:
            lines.append(f"{ctype} {rhs} = {step['src']};")
        result = f"_result{pos}"
        lines.append(f'{ctype} {result}; {{ _Pragma("STDC FP_CONTRACT OFF") '
                     f"{result} = {lhs} {_OP[step['op']]} {rhs}; }}")
        fix = f"gta4_sse_nan{bits}({lhs}, {rhs})"
        if right:
            test = f"isnan({rhs})" if left else f"(!isnan({lhs}) && isnan({rhs}))"
            fix = f"({test} ? {right.fix} : {fix})"
        if left:
            fix = f"(isnan({lhs}) ? {left.fix} : {fix})"
        if child:
            active[dst] = _Tree(result, fix, first, count)
        if child or parent == _DEAD:
            saved += 1
            lines.append(f"{step['dst']} = {result};")
        else:
            lines.append(f"{step['dst']} = GTA4_UNLIKELY(isnan({result})) ? {fix} : {result};")
        body[pos][1][:] = lines
    assert not active
    return saved
