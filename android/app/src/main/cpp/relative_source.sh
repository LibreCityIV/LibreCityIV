#!/usr/bin/env bash
# ThinLTO hashes source_filename before Clang applies -ffile-prefix-map.
# Keep Ninja's working directory, output and depfile arguments unchanged.
set -eu
runtime=$1
jni=$2
shift 2
args=("$@")
for ((i=0; i+1<$#; ++i)); do
    if [[ ${args[i]} == -c ]]; then
        source_file=${args[i+1]}
        case "$source_file" in
            "$runtime"/*) args[i+1]="fold8-runtime/${source_file#"$runtime"/}" ;;
            "$jni"/*) args[i+1]="fold8-jni/${source_file#"$jni"/}" ;;
            *) echo "Unexpected ThinLTO source: $source_file" >&2; exit 1 ;;
        esac
        exec "${args[@]}"
    fi
done
echo "Expected a Clang compile command" >&2
exit 1
