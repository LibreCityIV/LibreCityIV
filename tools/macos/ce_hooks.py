"""Use the same CE hook set when building and accepting a Mach-O archive."""
import re

DODGE = "L_0172D6A0"
DIE = "L_01659FB0"
DUEL = ("L_01664590", "L_01665A30", "L_01732050", DIE, "L_0165BE90")
CITY = ("L_00DE93E0", "L_00F97490", "L_01449BC0")
RECEIVE = "L_01665730"
IMG_LIST = "L_01366080"
IMG_MEMBER = "L_01425090"
ANDROID_LINKS = {"L_01484710", "L_01484820"}


def visual_hooks(root, *, melee_dodge=False, duel=False, counter_fall=False, city=False, mods=False):
    cmake = (root / "android/app/src/main/cpp/CMakeLists.txt").read_text()
    hooks = set(re.findall(r"--wrap=(L_[0-9A-F]{8})", cmake))
    # Core's optional, paired entity-pool operations are Android Lab only.
    # Keep validating the complete inventory before selecting the Mac subset.
    optional = ANDROID_LINKS | {DODGE, DIE}
    if not optional <= hooks or len(hooks - optional) != 10:
        raise ValueError("check Android CE hook inventory")
    hooks -= ANDROID_LINKS
    if not counter_fall:
        hooks.remove(DIE)
    if duel:
        hooks.update(DUEL)
    if city:
        if not duel:
            raise ValueError("city scenes use the private street camera and actor host")
        hooks.update(CITY)
        hooks.add(RECEIVE)
    if mods:
        if not city:
            raise ValueError("the read-only mod pack needs a private city host")
        hooks.update((IMG_LIST, IMG_MEMBER))
    return sorted(hooks if melee_dodge else hooks - {DODGE})
