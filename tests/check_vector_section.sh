#!/bin/sh
# Checks how the vector table section is selected: the macro in startup.cpp and the CMake part.
# With a cross-compiler it also builds the examples and checks that the table is at the start of the flash.
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
compiler=${1:-c++}
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT

fail() {
    printf '%s\n' "$1" >&2
    [ $# -lt 2 ] || cat "$2" >&2
    exit 1
}

# --- The macro. -Werror: the message about the default name must not break such builds
compile() {
    "$compiler" -std=c++20 -Wall -Wextra -Werror -c -I"$root/core" -I"$root/soc/arm" -I"$root/tests/reset_board" \
        "$@" "$root/startup/startup.cpp" -o "$out/startup.o" >"$out/log" 2>&1 || fail "startup.cpp does not compile" "$out/log"
}

compile
grep -q "STARTUP_VECTOR_SECTION is not defined" "$out/log" || fail "No message about the default section"
grep -aq "\.isr_vector" "$out/startup.o" || fail "The default section is not .isr_vector"
compile '-DSTARTUP_VECTOR_SECTION=".my_vectors"'
[ ! -s "$out/log" ] || fail "Unexpected output with an explicit section" "$out/log"
grep -aq "\.my_vectors" "$out/startup.o" || fail "The explicit section is not used"
if grep -aq "\.isr_vector" "$out/startup.o"; then fail "The default section is used with an explicit one"; fi

# --- CMake
configure() {
    rm -rf "$out/build"
    cmake -S "$root/tests/vector_section" -B "$out/build" -DCMAKE_CXX_COMPILER="$compiler" \
        -DCMAKE_SYSTEM_NAME=Generic -DCMAKE_TRY_COMPILE_TARGET_TYPE=STATIC_LIBRARY "$@" >"$out/log" 2>&1
}

expect_sections() {
    while read -r target section; do
        grep "CMakeFiles/$target\.dir" "$out/build/compile_commands.json" >"$out/command" || fail "No target $target"
        case $section in
            none) if grep -q STARTUP_VECTOR_SECTION "$out/command"; then fail "$target has a section" "$out/command"; fi ;;
            *) grep -Fq "STARTUP_VECTOR_SECTION=\\\\\\\"$section\\\\\\\"" "$out/command" ||
                fail "$target: expected $section" "$out/command" ;;
        esac
    done
}

expect_error() {
    message=$1
    shift
    if configure "$@"; then fail "Configured without an error: $message"; fi
    # CMake wraps long lines
    tr -s ' \n' ' ' <"$out/log" | grep -Fq "$message" || fail "Expected an error: $message" "$out/log"
}

configure || fail "CMake failed" "$out/log"
expect_sections <<EOF
unset none
property .from_property
linked .vectors
linked_property .from_property
linked_script .intvecs
separate .vectors
shell .vectors
linker .vectors
linker_shell .vectors
driver .vectors
lld .vectors
relative .vectors
directories .vectors
genex_other .vectors
late .vectors
EOF

configure -DSTARTUP_VECTOR_SECTION=.from_variable || fail "CMake failed" "$out/log"
expect_sections <<EOF
unset .from_variable
property .from_property
linked .from_variable
EOF

configure "-DCMAKE_EXE_LINKER_FLAGS=-Wl,--gc-sections -T \"$root/tests/vector_section/vectors.ld\"" -DCASE=FLAGS ||
    fail "CMake failed" "$out/log"
expect_sections <<EOF
flags .vectors
EOF

expect_error "is not a valid STARTUP_VECTOR_SECTION name" '-DSTARTUP_VECTOR_SECTION=.a"b'
expect_error "no linker script (-T) in the link options of no_script" -DCASE=NO_SCRIPT
expect_error "is a generator expression" -DCASE=GENEX
expect_error "is a generator expression" -DCASE=GENEX_OPTION
expect_error "a library directory that is searched first is not known" -DCASE=GENEX_INCLUDE
expect_error "a library directory that is searched first is not known" -DCASE=GENEX_INCLUDE_OPTION
expect_error "a library directory is a generator expression" -DCASE=GENEX_DIRECTORY
expect_error "several sections can hold the vector table" -DCASE=AMBIGUOUS

configure -DCASE=GENEX_INCLUDE_AFTER || fail "CMake failed" "$out/log"
expect_sections <<EOF
genex_include .vectors
EOF

# Make runs the linker in the directory of the target, Ninja in the top one
configure -G "Unix Makefiles" -DCASE=WORKING_DIRECTORY || fail "CMake failed" "$out/log"
expect_sections <<EOF
working_directory .vectors
working_directory_include .vectors
EOF
if command -v ninja >/dev/null; then
    configure -G Ninja -DCASE=WORKING_DIRECTORY || fail "CMake failed" "$out/log"
    expect_sections <<EOF
working_directory .intvecs
working_directory_include .intvecs
EOF
fi

# A changed script is read again
cp "$root/tests/vector_section/vectors.ld" "$out/changed.ld"
printf 'INCLUDE changed.ld\n' >"$out/top.ld"
configure -DCASE=EXTERNAL "-DSCRIPT=$out/top.ld" || fail "CMake failed" "$out/log"
expect_sections <<EOF
external .vectors
EOF
sleep 1
sed 's/\.vectors/.intvecs/' "$root/tests/vector_section/vectors.ld" >"$out/changed.ld"
cmake --build "$out/build" --target nothing >"$out/log" 2>&1 || fail "Build failed" "$out/log"
expect_sections <<EOF
external .intvecs
EOF

# --- The examples
case $("$compiler" -dumpmachine) in
    arm-none-eabi)
        check_board() {
            board=$1 address=$2 source=$3
            work="$out/$(basename "$source")-$board"
            mkdir "$work"
            cmake -S "$source" -B "$work/build" -DCMAKE_TOOLCHAIN_FILE="$source/examples/gcc-arm-none-eabi.cmake" \
                -DSTARTUP_BOARD="$board" >"$work/log" 2>&1 || fail "$board: CMake failed" "$work/log"
            cmake --build "$work/build" >"$work/log" 2>&1 || fail "$board: build failed" "$work/log"
            arm-none-eabi-nm "$work/build/examples/blink.elf" >"$work/symbols"
            grep -q "^$address . .*12vector_table" "$work/symbols" ||
                fail "$board: no vector table at $address" "$work/symbols"
        }

        # The same with another section name in the linker scripts
        mkdir "$out/renamed"
        cp -r "$root/CMakeLists.txt" "$root/cmake" "$root/core" "$root/examples" "$root/soc" "$root/startup" \
            "$root/tools" "$out/renamed"
        for script in "$out"/renamed/examples/bsp/*/*.ld; do
            sed 's/(\.isr_vector)/(.vectors)/' "$script" >"$out/script"
            cp "$out/script" "$script"
        done
        for source in "$root" "$out/renamed"; do
            # The boards are built in parallel, each one in its own directory
            jobs=
            for board in NucleoF411RE:08000000 nRF54L15DK:00000000 FRDM-MCXA156:00000000 EK-RA8M1:02000000; do
                (trap - EXIT; check_board "${board%:*}" "${board#*:}" "$source") &
                jobs="$jobs $!"
            done
            failed=
            for job in $jobs; do wait "$job" || failed=1; done
            [ -z "$failed" ] || exit 1
        done ;;
    *)
        printf 'Not arm-none-eabi: the examples are not built\n' ;;
esac
printf 'Vector section checks passed with %s\n' "$compiler"
