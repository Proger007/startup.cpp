#pragma once

// A board that runs on the host: check_init_sequence.sh calls the real Reset_Handler with it
#include "Base.h"
#include "CortexMTraits.h"
#include "Sections.h"
#include "VectorTable.h"

extern uintptr_t stack_top;
void first_hook();
void second_hook();

// Checks the order of the hooks and exits, see reset_handler.cpp
struct TestEntry
{
    static constexpr bool RunsConstructors = false;
    static void run();
};

struct HostBoard
{
    using CoreTraits = CM4Traits;
    using VectorTable = startup::vector_table::Table<CoreTraits, &stack_top, Reset_Handler, Default_Handler>;
    using Entry = TestEntry;
    using InitSequence = startup::sections::Runner<
        startup::sections::Runner<startup::sections::Hook<first_hook>>,
        startup::sections::Runner<startup::sections::Runner<startup::sections::Hook<second_hook>>>>;
};

using Board = HostBoard;
