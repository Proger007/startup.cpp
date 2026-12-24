#include <cstdint>

#include "Base.h"
#include "Entry.h"
#include "Sections.h"
#include "board.h"

namespace {
    template <typename T>
    __attribute__((always_inline))
    inline void try_soc_early_init()
    {
        if constexpr (requires { T::System::InitEarly(); })
        {
            T::System::InitEarly();
        }
    }

    // Board::Entry is optional, main is called directly without it
    template <typename T>
    struct SelectEntry { using type = startup::entry::Main; };

    template <typename T>
    requires requires { typename T::Entry; }
    struct SelectEntry<T> { using type = typename T::Entry; };

    using Entry = SelectEntry<Board>::type;

    static_assert(startup::entry::EntryPoint<Entry>,
        "Board::Entry must provide RunsConstructors and static void run()");
    static_assert(!Entry::RunsConstructors || startup::sections::CallFree<Board::SectionsInitSequence>,
        "Board::Entry runs static constructors itself: remove Call<...> from SectionsInitSequence, or they run twice. "
        "A custom sequence or operation must declare CallsFunctions = false");
}

void Reset_Handler()
{
    try_soc_early_init<Board>();

    Board::SectionsInitSequence::execute();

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
