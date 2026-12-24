#pragma once

#include <concepts>

#include "Base.h"

// The start symbol of the C library (crt0). Needed only by entry::CLibrary.
extern "C" [[noreturn]] void _start(); // NOLINT(*-reserved-identifier)

namespace startup
{
    /// @brief Calls the application main. Use it from a custom entry, e.g. from the first RTOS thread.
    /// ISO C++ forbids calling main, a freestanding startup has to: __extension__ tells -Wpedantic it is
    /// deliberate. Keep it out of templates, GCC ignores __extension__ there.
    __attribute__((always_inline))
    inline int call_main()
    {
        return __extension__ main();
    }
}

namespace startup::entry
{
    /// @brief The last step of Reset_Handler.
    template<typename T>
    concept EntryPoint = requires
    {
        { T::RunsConstructors } -> std::convertible_to<bool>; ///< The entry calls static constructors itself.
        { T::run() } -> std::same_as<void>;
    };

    /// @brief Calls main directly. The default one.
    struct Main
    {
        static constexpr bool RunsConstructors = false;

        __attribute__((always_inline))
        static inline void run() { call_main(); }
    };

    /// @brief Starts through the C library: it zeroes .bss, runs static constructors, calls main and exit.
    /// Link without -nostartfiles.
    struct CLibrary
    {
        static constexpr bool RunsConstructors = true;

        __attribute__((always_inline))
        static inline void run() { _start(); }
    };
}
