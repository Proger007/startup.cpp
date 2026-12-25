#!/bin/sh
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
compiler=${1:-c++}

compile() {
    "$compiler" -std=c++20 -Wall -Wextra -pedantic-errors -fsyntax-only \
        -I"$root/core" -I"$root/soc/arm" \
        -I"$root/examples/soc/ST/STM32F411" -I"$root/examples/soc/Nordic/nRF54L" \
        -I"$root/examples/soc/NXP/MCXA156" -I"$root/examples/soc/Renesas/RA8M1" \
        "$@" "$root/tests/vector_table.cpp"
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
expect_failure FOREIGN_DEVICE "IRQ enum does not belong to this vector table"
expect_failure WRONG_CORE "IRQ enum does not belong to this vector table"
expect_failure UNAVAILABLE_EXCEPTION "core exception is unavailable for this vector table"
expect_failure RAW_INTEGER "is_enum_v"
expect_failure DUPLICATE_ALIAS "IRQ is bound more than once"
expect_failure OUT_OF_RANGE "IRQ number does not fit into the vector table"
expect_failure RESET_SLOT "Stack Pointer and Reset slots cannot be rebound"
printf 'Vector table checks passed with %s\n' "$compiler"
