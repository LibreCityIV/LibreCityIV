"""Bind FusionFix 5.1.2's emissive material rule in a private Mac lift.

The original FF hook branches around the command for non-emissive groups.
CE already takes that branch for all but 4 and 5. Keep that branch and
change only the command argument during a selected street comparison.
"""
from hashlib import sha256
import re

FIXES = "2de10a0bcdbd5315d8187bfc54c9c553b0069d48ee219f374c1300c63740242a"
COMVARS = "5a238d26b3210ba7f8136c62be67ec3f739f9799d9d2d6deae729c69d73582ed"
OWNER = "07ef55737ff42551ada8aad98f4ac8ff54e4e2536afde97751087f01d430f399"
UNIT = "gta4_chunk_070.c"


def module(source, name, pin):
    raw = (source/"source"/(name+".ixx")).read_bytes()
    if sha256(raw).hexdigest() != pin:
        raise ValueError(f"expected unmodified FusionFix v5.1.2 {name}")
    return raw.decode("utf-8-sig").splitlines()


def prepare_emissive(source, game, chunks, output):
    from mod_sdk import Resolver, match
    r = Resolver.from_game(game)
    fixes = module(source, "fixes", FIXES)
    common = module(source, "comvars", COMVARS)

    def site(lines, number, expected):
        hits = [addr for pat in re.findall('"([?a-fA-F0-9 ]+)"', lines[number-1])
                for addr in match(pat,r.data,r.base)]
        if hits != [expected]:
            raise ValueError(f"unexpected FusionFix emissive binding at line {number}")
        return expected

    site(fixes,780,0x014739C3)
    site(fixes,811,0x014739DD)
    phase = r.pointer(site(common,3239,0x01417A20)+2)
    cutscene = r.pointer(site(common,3334,0x01352D7D)+1)
    if (phase,cutscene) != (0x01C8B1B8,0x01C25764):
        raise ValueError("unrecognized IV camera or cutscene name")
    text = (chunks/UNIT).read_text()
    a = text.index("void L_01472A90(CPU * __restrict c)\n{")
    b = text.index("\n}",a)+2
    body = text[a:b]
    if sha256(body.encode()).hexdigest() != OWNER:
        raise ValueError("unexpected material submission in the CE lift")
    line, = [s for s in body.splitlines() if "014739DD:" in s]
    if line.count("push32(c, 0x1u);") != 1:
        raise ValueError("unexpected CE depth command")
    changed = line.replace("0x1u", "gta4_ff_emissive_depth(c->edi)")
    updated = text[:a]+body.replace(line,changed)+text[b:]
    with (output/UNIT).open("x") as stream:
        stream.write("extern unsigned gta4_ff_emissive_depth(unsigned);\n"+updated)
    with (output/"iv_ce_bindings.h").open("a") as header:
        header.write(f"\n#define FF_EMISSIVE_PHASE 0x{phase:08X}u\n"
                     f"#define FF_EMISSIVE_CUTSCENE 0x{cutscene:08X}u\n")
