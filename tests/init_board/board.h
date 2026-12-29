#pragma once

// A minimal board for check_init_sequence.sh: startup.cpp is compiled with it
#include "Base.h"
#include "CortexMTraits.h"
#include "Entry.h"
#include "Sections.h"
#include "VectorTable.h"

extern uintptr_t stack_top;
extern startup::sections::FuncPtr init_start, init_end;
extern uint32_t bss_start, bss_end, data_load, data_start, data_end;
void hook();
void other_hook();
void hook_with_argument(int);
// A default that another file can override
[[gnu::weak]] void weak_hook() {}

struct TestBoard
{
    using CoreTraits = CM4Traits;
    using VectorTable = startup::vector_table::Table<CoreTraits, &stack_top, Reset_Handler, Default_Handler>;
    using init_array = startup::sections::CallableSection<&init_start, &init_end>;
    using bss = startup::sections::VmaSection<&bss_start, &bss_end>;
    using data = startup::sections::LmaVmaSection<&data_load, &data_start, &data_end>;
    using other_bss = startup::sections::VmaSection<&data_start, &data_end>;

    // A group can be a named type derived from a Runner
    struct OnChip : startup::sections::Runner<startup::sections::Zero<bss>, startup::sections::Copy<data>> {};

#if defined(WRONG_SIGNATURE)
    using InitSequence = startup::sections::Runner<startup::sections::Hook<hook_with_argument>>;
#elif defined(NULL_HOOK)
    using InitSequence = startup::sections::Runner<startup::sections::Hook<nullptr>>;
#elif defined(NO_SEQUENCE)
#elif defined(CONSTRUCTORS_TWICE)
    using Entry = startup::entry::CLibrary;
    using InitSequence = startup::sections::Runner<startup::sections::Hook<hook>, startup::sections::Call<init_array>>;
#elif defined(NESTED_CONSTRUCTORS_TWICE)
    using Entry = startup::entry::CLibrary;
    using InitSequence = startup::sections::Runner<startup::sections::Hook<hook>,
        startup::sections::Runner<startup::sections::Runner<startup::sections::Call<init_array>>>>;
#elif defined(REPEATED_ZERO)
    using InitSequence = startup::sections::Runner<startup::sections::Zero<bss>, startup::sections::Hook<hook>,
                                                   startup::sections::Zero<bss>>;
#elif defined(REPEATED_COPY)
    using InitSequence = startup::sections::Runner<OnChip, startup::sections::Runner<startup::sections::Copy<data>>>;
#elif defined(REPEATED_CALL)
    using InitSequence = startup::sections::Runner<startup::sections::Runner<startup::sections::Call<init_array>>,
        startup::sections::Runner<startup::sections::Runner<startup::sections::Call<init_array>>>>;
#elif defined(REPEATED_GROUP)
    using InitSequence = startup::sections::Runner<OnChip, startup::sections::Hook<hook>, OnChip>;
#elif defined(REPEATED_HOOK)
    using InitSequence = startup::sections::Runner<startup::sections::Hook<hook>, OnChip,
        startup::sections::Runner<startup::sections::Hook<hook>>>;
#elif defined(REPEATED_CUSTOM)
    struct Custom { static void run() {} };
    using InitSequence = startup::sections::Runner<Custom, startup::sections::Runner<Custom>>;
#elif defined(WEAK_HOOK)
    using InitSequence = startup::sections::Runner<startup::sections::Hook<weak_hook>, startup::sections::Hook<hook>>;
#elif defined(REPEATED_WEAK_HOOK)
    using InitSequence = startup::sections::Runner<startup::sections::Hook<weak_hook>,
        startup::sections::Runner<startup::sections::Hook<weak_hook>>>;
#elif defined(OWN_STEPS_MEMBER)
    // Steps is not a reserved name in a custom operation
    struct WithType { using Steps = int; static void run() {} };
    struct WithValue { static constexpr int Steps = 3; static void run() {} };
    using InitSequence = startup::sections::Runner<WithType, startup::sections::Runner<WithValue>, OnChip>;
#elif defined(REPEATED_OWN_STEPS_MEMBER)
    struct WithType { using Steps = int; static void run() {} };
    using InitSequence = startup::sections::Runner<WithType, startup::sections::Runner<WithType>>;
#elif defined(DISTINCT_STEPS)
    // Another section, an empty group used twice, and a function called twice on purpose
    using InitSequence = startup::sections::Runner<startup::sections::Hook<[] { hook(); }>, OnChip,
        startup::sections::Runner<>, startup::sections::Zero<other_bss>, startup::sections::Runner<>,
        startup::sections::Hook<[] { hook(); }>>;
#elif defined(NOT_RUNNABLE)
    struct InitSequence {};
#elif defined(C_LIBRARY)
    using Entry = startup::entry::CLibrary;
    using InitSequence = startup::sections::Runner<startup::sections::Hook<hook>>;
#elif defined(EMPTY_SEQUENCE)
    using InitSequence = startup::sections::Runner<>;
#else
    using InitSequence = startup::sections::Runner<startup::sections::Hook<hook>, startup::sections::Call<init_array>,
                                                   startup::sections::Hook<other_hook>>;
#endif
};

using Board = TestBoard;
