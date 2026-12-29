#!/bin/sh
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
compiler=${1:-c++}
section='-DSTARTUP_VECTOR_SECTION=".isr_vector"'

compile() {
    "$compiler" -std=c++20 -Wall -Wextra -pedantic-errors -fsyntax-only \
        -I"$root/core" -I"$root/soc/arm" -I"$root/tests/init_board" \
        "$section" "$@" "$root/startup/startup.cpp"
}

expect_failure() {
    if output=$(compile "-D$1" 2>&1); then
        printf '%s unexpectedly compiled\n' "$1" >&2
        exit 1
    fi
    if ! printf '%s\n' "$output" | grep -Fq "$2"; then
        printf '%s failed with an unexpected diagnostic\n%s\n' "$1" "$output" >&2
        exit 1
    fi
}

compile
compile -DEMPTY_SEQUENCE
compile -DC_LIBRARY
compile -DDISTINCT_STEPS
compile -DWEAK_HOOK
compile -DOWN_STEPS_MEMBER
expect_failure WRONG_SIGNATURE "hook_with_argument"
expect_failure NULL_HOOK "the function must not be null"
expect_failure NO_SEQUENCE "InitSequence"
expect_failure CONSTRUCTORS_TWICE "or they run twice"
expect_failure NESTED_CONSTRUCTORS_TWICE "or they run twice"
for repeated in REPEATED_ZERO REPEATED_COPY REPEATED_CALL REPEATED_GROUP REPEATED_HOOK REPEATED_CUSTOM \
        REPEATED_WEAK_HOOK REPEATED_OWN_STEPS_MEMBER; do
    expect_failure $repeated "a step is repeated in the sequence"
done
expect_failure NOT_RUNNABLE "InitSequence must provide static void run()"

case $("$compiler" -dumpmachine) in
    *-none-*|*-unknown-none*)
        printf 'Cross-compiler: the sequence is not run\n' ;;
    *)
        out=$(mktemp -d)
        trap 'rm -rf "$out"' EXIT
        for flags in -O0 -Os -O2 -O3 "-Os -flto" "-O2 -flto" "-O3 -flto"; do
            # $flags is split into separate options on purpose
            "$compiler" -std=c++20 -Wall -Wextra $flags -I"$root/core" "$root/tests/init_sequence.cpp" -o "$out/test"
            "$out/test" || { printf 'The sequence failed at %s\n' "$flags" >&2; exit 1; }
            "$compiler" -std=c++20 -Wall -Wextra $flags -I"$root/core" -I"$root/soc/arm" -I"$root/tests/reset_board" \
                "$section" "$root/startup/startup.cpp" "$root/tests/reset_handler.cpp" -o "$out/reset"
            "$out/reset" || { printf 'Reset_Handler failed at %s\n' "$flags" >&2; exit 1; }
        done ;;
esac
printf 'Init sequence checks passed with %s\n' "$compiler"
