"""Opt in to the CE scene clock in the private Mac FF weather translation."""
from hashlib import sha256


def scene_weather(weather: bytes, hooks: bytes) -> bytes:
    """Run after ff_stage.pinned and before the output fingerprint. No file writes."""
    if (sha256(weather).hexdigest() != "467a952cf9884d0d069039a7fee3c4fa9a3a249fdacb26c42a74b6ee886c511c" or
            sha256(hooks).hexdigest() != "f14aa4432c912d88394ca9c53e4b7347119a4adce16e4e5fe3c195f8f2797e8e"):
        raise ValueError("unexpected SDK6 weather or clock implementation")

    # Use the same validated addresses and per-field fallback as ff_begin_draw.
    # The static helper belongs to a different translation unit in SDK6.
    start = hooks.index(b"static uint32_t clock_part(")
    clock = hooks[start:hooks.index(b"\n}", start)+2]
    config = weather.index(b"int ff_weather_configure(")
    setup = weather.index(b"    cycle.enabled = 1;", config)
    seconds = weather.index(b"    int second =", weather.index(b"void ff_weather_update_ce("))
    return b"".join((
        weather[:config],
        b'#include "iv_ce_bindings.h"\n#include <stdlib.h>\n', clock,
        b"\nstatic int ff_follow_scene;\n\n",
        weather[config:setup],
        b'    const char *scene = getenv("GTA4_MAC_FF_SCENE_CLOCK");\n'
        b'    ff_follow_scene = scene && !strcmp(scene, "1");\n',
        weather[setup:seconds],
        b"    if (ff_follow_scene) {\n"
        b"        hour = clock_part(GVA(FF_GAME_HOUR));\n"
        b"        minute = clock_part(GVA(FF_GAME_MINUTE));\n"
        b"    }\n",
        weather[seconds:],
    ))
