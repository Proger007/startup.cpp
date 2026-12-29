#include <cstdint>

#include "Base.h"
#include "Entry.h"
#include "Sections.h"
#include "board.h"

namespace {
    // Board::Entry is optional, main is called directly without it
    template <typename T>
    struct SelectEntry { using type = startup::entry::Main; };

    template <typename T>
    requires requires { typename T::Entry; }
    struct SelectEntry<T> { using type = typename T::Entry; };

    using Entry = SelectEntry<Board>::type;

    static_assert(startup::entry::EntryPoint<Entry>,
        "Board::Entry must provide RunsConstructors and static void run()");
    static_assert(startup::sections::Runnable<Board::InitSequence>,
        "Board::InitSequence must provide static void run(), e.g. startup::sections::Runner<...>");
    static_assert(!Entry::RunsConstructors || startup::sections::CallFree<Board::InitSequence>,
        "Board::Entry runs static constructors itself: remove Call<...> from InitSequence, or they run twice. "
        "A custom sequence or operation must declare CallsFunctions = false");
}

void Reset_Handler()
{
    Board::InitSequence::run();

    Entry::run();

    while (true) {}
}

void Default_Handler()
{
    while (true) {}
}

[[gnu::section(".isr_vector"), gnu::used]]
alignas(Board::CoreTraits::VectorTableAlignment)
constexpr auto vector_table = Board::VectorTable::generate(std::make_index_sequence<Board::CoreTraits::VectorTableSize>{});
