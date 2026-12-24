#pragma once

#include <bit>
#include <cstddef>
#include <cstdint>

namespace startup::vector_table
{
    // Stack pointer followed by the 15 Cortex-M exception slots.
    constexpr int IRQn_Offset = 16;

    template<std::size_t ExternalIrqCount, std::size_t Alignment = 0>
    struct VectorTableLayout
    {
        static constexpr std::size_t VectorTableSize = IRQn_Offset + ExternalIrqCount;

    private:
        static constexpr std::size_t TableBytes = VectorTableSize * sizeof(std::uintptr_t);
        static constexpr std::size_t MinimumAlignment = std::bit_ceil(TableBytes < 128 ? 128 : TableBytes);
        static_assert(Alignment == 0 || (std::has_single_bit(Alignment) && Alignment >= MinimumAlignment),
            "Vector table alignment must be a power of two and meet the minimum for this table");

    public:
        static constexpr std::size_t VectorTableAlignment = Alignment == 0 ? MinimumAlignment : Alignment;
    };
}
