"""Use the same CE hook set when building and accepting a Mach-O archive."""
import re

DODGE = "L_0172D6A0"
DUEL = ("L_01664590", "L_01665A30", "L_01732050", "L_01659FB0", "L_0165BE90")


def visual_hooks(root, *, melee_dodge=False, duel=False):
    cmake = (root / "android/app/src/main/cpp/CMakeLists.txt").read_text()
    hooks = set(re.findall(r"--wrap=(L_[0-9A-F]{8})", cmake))
    # Android lists conditional features too. Keep existing ten-hook Mac
    # archives valid and reject mixing them with a dodge-enabled executable.
    if DODGE not in hooks or len(hooks - {DODGE}) != 10:
        raise ValueError("check Android CE hook inventory")
    if duel:
        hooks.update(DUEL)
    return sorted(hooks if melee_dodge else hooks - {DODGE})
