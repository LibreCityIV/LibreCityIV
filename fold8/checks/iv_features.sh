#!/bin/bash
# Run from the repository root on macOS with the owner's CE translation.
set -euo pipefail
: "${CHUNKS:?Set CHUNKS to the chunks directory of your CE translation}"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
build_example() {
    local name=$1
    shift
    clang -std=c11 -O2 -DGTA4_FOLD8_CE=1 -Wl,-dead_strip -Wno-parentheses-equality \
        -Iruntime/core -Iruntime/weather -Iruntime/motion -I"$CHUNKS" \
        "fold8/checks/$name.c" "$@" -o "$work/$name"
    "$work/$name"
}
build_example ripple_contacts runtime/weather/ripple_contacts.c \
    -DL_012EE720=__wrap_L_012EE720 -DL_012F0310=__wrap_L_012F0310 -D__real_L_015DDBC0=L_015DDBC0 \
    "$CHUNKS"/gta4_chunk_{008,161,205}.c
build_example iv_ripples runtime/weather/{iv_ripples,ce_ripple_edge}.c -DL_0144F670=__wrap_L_0144F670 \
    "$CHUNKS"/gta4_chunk_{019,041,132,162,218}.c
build_example iv_getup runtime/motion/iv_getup.c
# On macOS, redirect each caller when compiling it (the Android link uses --wrap).
clang -std=c11 -O2 -DGTA4_FOLD8_CE=1 -Wno-parentheses-equality -Iruntime/core -I"$CHUNKS" \
    -DL_01206EB0=__wrap_L_01206EB0 -c "$CHUNKS/gta4_chunk_230.c" -o "$work/reference.o"
build_example ce_getup runtime/motion/{ce_getup,iv_getup,ce_phases,ce_pose,ce_sweep}.c \
    -D__real_L_016013E0=L_016013E0 -D__real_L_01206EB0=L_01206EB0 -DL_01206D30=__wrap_L_01206D30 \
    "$work/reference.o" "$CHUNKS"/gta4_chunk_{151,157}.c
build_example ce_gust -DGTA4_GUST_LIFT "$CHUNKS"/gta4_chunk_{010,024,105,119,130,159,230}.c
build_example iv_weather runtime/weather/iv_weather.c \
    -D__real_L_0147FBF0=L_0147FBF0 -D__real_L_01456AB0=L_01456AB0 -D__real_L_015B5D20=L_015B5D20 \
    "$CHUNKS"/gta4_chunk_{015,024,198}.c
