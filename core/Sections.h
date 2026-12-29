//
// Created by root on 12/20/25.
//

#pragma once

#include <cstddef>
#include <cstdint>
#include <concepts>

namespace startup::sections
{
    // 1. Data concepts. Define constraints on memory regions

    /// @brief Defines Virtual Memory Section.
    template<typename T>
    concept VirtualMemory = requires
    {
        { T::vma() } -> std::convertible_to<uint32_t*>; ///< Virtual Memory Address Start.
        { T::end() } -> std::convertible_to<uint32_t*>; ///< Virtual Memory Address End.
    };

    template<typename T>
    concept LoadableMemory = VirtualMemory<T> && requires
    {
        { T::lma() } -> std::convertible_to<uint32_t*>;
    };

    using FuncPtr = void (*)();
    template<typename T>
    concept FunctionTable = requires
    {
        { T::start() } -> std::convertible_to<FuncPtr*>;
        { T::end() } -> std::convertible_to<FuncPtr*>;
    };

    // 2. Action concepts. Define constraints on operations
    template<typename T>
    concept Runnable = requires
    {
        { T::run() } -> std::same_as<void>;
    };

    // 3. Section models.
    template<uint32_t* TLoad, uint32_t* TVirt, uint32_t* TEnd>
    struct LmaVmaSection
    {
        static constexpr uint32_t* lma() { return TLoad; }
        static constexpr uint32_t* vma() { return TVirt; }
        static constexpr uint32_t* end() { return TEnd; }
    };

    template<uint32_t* TVirt, uint32_t* TEnd>
    struct VmaSection
    {
        static constexpr uint32_t* vma() { return TVirt; }
        static constexpr uint32_t* end() { return TEnd; }
    };

    template<FuncPtr* TStart, FuncPtr* TEnd>
    struct CallableSection
    {
        static constexpr FuncPtr* start() { return TStart; }
        static constexpr FuncPtr* end() { return TEnd; }
    };

    // 4. Operations.
    template<LoadableMemory TSection>
    struct Copy
    {
        static constexpr bool CallsFunctions = false;

        __attribute__((always_inline))
        static inline void run()
        {
            auto src = static_cast<std::uint32_t*>(__builtin_assume_aligned(TSection::lma(), sizeof(std::uint32_t)));
            auto dst = static_cast<std::uint32_t*>(__builtin_assume_aligned(TSection::vma(), sizeof(std::uint32_t)));
            const auto end = static_cast<std::uint32_t*>(__builtin_assume_aligned(TSection::end(), sizeof(std::uint32_t)));
            while (dst != end)
            {
                *dst++ = *src++;
            }
        }
    };

    template<VirtualMemory TSection>
    struct Zero
    {
        static constexpr bool CallsFunctions = false;

        __attribute__((always_inline))
        static inline void run()
        {
            auto dst = static_cast<std::uint32_t*>(__builtin_assume_aligned(TSection::vma(), sizeof(std::uint32_t)));
            const auto end = static_cast<std::uint32_t*>(__builtin_assume_aligned(TSection::end(), sizeof(std::uint32_t)));
            while (dst != end)
            {
                *dst++ = 0;
            }
        }
    };

    template<FunctionTable TSection>
    struct Call
    {
        static constexpr bool CallsFunctions = true;

        __attribute__((always_inline))
        static inline void run()
        {
            auto func = TSection::start();
            const auto end = TSection::end();

            while (func != end)
            {
                (*func)();
                ++func;
            }
        }
    };

    /// @brief Calls one function: SystemInit, clock setup, external memory controller, etc.
    /// It can use only the memory that is ready at its place in the sequence.
    /// CallsFunctions is about function tables, a hook must not run static constructors.
    template<FuncPtr Function>
    struct Hook
    {
        // Compares types, not addresses: the address of a weak function is not a constant expression
        static_assert(!std::same_as<Hook, Hook<nullptr>>, "Hook: the function must not be null");

        static constexpr bool CallsFunctions = false;

        __attribute__((always_inline))
        static inline void run() { Function(); }
    };

    /// @brief An operation or a sequence that is known not to call function tables, e.g. static constructors.
    /// A custom one without CallsFunctions does not satisfy it: it may call them.
    template<typename T>
    concept CallFree = requires { requires !T::CallsFunctions; };

    // 5. The runner engine.

    /// @brief Keeps the compiler from moving or caching memory accesses across a step. The operations access
    /// memory through linker symbols, so the compiler does not know that e.g. Zero<bss> changes a global variable.
    /// It is not a CPU barrier: a hook that enables a memory or changes the MPU has to issue DSB/ISB itself.
    __attribute__((always_inline))
    inline void compiler_barrier() { __asm__ volatile("" ::: "memory"); }

    /// @brief The steps of a group. A step whose nested type Steps is a StepList is a group, the checks look inside
    /// of it. Any other step is a single operation, whatever its own members are called.
    template<typename... Operations>
    struct StepList { using Steps = StepList; };

    namespace checks
    {
        template<typename T>
        inline constexpr bool is_step_list = false;

        template<typename... Operations>
        inline constexpr bool is_step_list<StepList<Operations...>> = true;

        template<typename Step>
        concept Group = requires { requires is_step_list<typename Step::Steps>; };

        /// @brief How many times Operation occurs in the tree of Step.
        template<typename Operation, typename Step>
        consteval std::size_t count_operation()
        {
            if constexpr (Group<Step>)
            {
                return []<typename... Children>(StepList<Children...>)
                {
                    return (std::size_t{0} + ... + count_operation<Operation, Children>());
                }(typename Step::Steps{});
            }
            else
            {
                return std::same_as<Operation, Step> ? 1 : 0;
            }
        }

        template<typename Root, typename Step = Root>
        consteval bool operations_are_unique()
        {
            if constexpr (Group<Step>)
            {
                return []<typename... Children>(StepList<Children...>)
                {
                    return (operations_are_unique<Root, Children>() && ...);
                }(typename Step::Steps{});
            }
            else
            {
                static_assert(count_operation<Step, Root>() == 1,
                    "Runner: a step is repeated in the sequence, check the nested runners too");
                return true;
            }
        }
    }

    /// @brief Runs the operations in the order they are listed. A runner is an operation too, so runners can be nested:
    /// the tree runs depth-first and is inlined like a flat list. An empty runner does nothing.
    /// Every step can occur only once in the whole tree.
    template<Runnable... Operations>
    struct Runner
    {
        using Steps = StepList<Operations...>;
        static_assert(checks::operations_are_unique<Steps>());

        static constexpr bool CallsFunctions = !(CallFree<Operations> && ...);

        __attribute__((always_inline))
        static inline void run()
        {
            ((Operations::run(), compiler_barrier()), ...);
        }
    };
}
