"""One CE hook inventory for building and checking the Mach-O archive."""
import re

# The Android-only entity-link option is not linked by MacVisual.cmake.
ENTITY_LINKS = {"L_01484710", "L_01484820"}
VISIBILITY = {"L_01478680", "L_014934E0"}


def visual_hooks(root, visibility=False):
    cmake = (root / "android/app/src/main/cpp/CMakeLists.txt").read_text()
    hooks = set(re.findall(r"--wrap=(L_[0-9A-F]{8})", cmake))
    mac = hooks - ENTITY_LINKS
    if not ENTITY_LINKS <= hooks or len(mac) != 10 or hooks & VISIBILITY:
        raise ValueError("check Android CE hook inventory")
    return sorted(mac | VISIBILITY if visibility else mac)
