#!/bin/bash
# Exercise the Mach-O wrappers and compiled CE routines without launching the game.
# Each fixture provides its own controlled stimuli and stubs for unrelated calls.
set -euo pipefail
lib="$(cd "$(dirname "${1:?pass the path to libgta4lifted.a}")" && pwd -P)/$(basename "$1")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$(dirname "$0")/../.."
base=(-arch arm64 -std=c11 -O1 -DGTA4_FOLD8_CE=1 -Iruntime/core -Iruntime/motion -Iruntime/weather)
test_case() {
    local name="$1" entries="$2" pieces="$3" item
    shift 3
    local defs=() objs=(lift_wrap.o)
    for item in $entries; do defs+=("-D__wrap_L_$item=L_$item"); done
    for item in $pieces; do objs+=("gta4_chunk_$item.o"); done
    # Link just the tested chunks. Pulling the full graph into these specific
    # fixtures would shadow their stubbed external calls.
    (cd "$work" && xcrun ar -x "$lib" "${objs[@]}")
    clang "${base[@]}" "${defs[@]}" -c "fold8/checks/$name.c" -o "$work/$name.o"
    clang "${base[@]}" -Wl,-dead_strip "$work/$name.o" "$@" "${objs[@]/#/$work/}" -o "$work/$name"
    "$work/$name"
}
test_case ripple_contacts 015DDBC0 '008 161 205' runtime/weather/ripple_contacts.c
test_case iv_ripples 0144F670 '019 041 132 162 218' runtime/weather/{iv_ripples,ce_ripple_edge}.c
test_case ce_getup 016013E0 '151 157 230' runtime/motion/{ce_getup,iv_getup,ce_phases,ce_pose,ce_sweep}.c
test_case iv_weather '0147FBF0 01456AB0 015B5D20' '015 024 198' runtime/weather/iv_weather.c
