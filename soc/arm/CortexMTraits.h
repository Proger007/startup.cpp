#pragma once

#include "VectorTableLayout.h"

// Keep CMSIS core and vendor device headers in separate translation units.
// Their macros, such as SysTick, collide with the exception names below.
namespace startup::arm
{
    struct Armv6MExceptions
    {
        using ArchitectureIrqs = Armv6MExceptions;

        enum class Exception : int
        {
            NMI = -14,
            HardFault = -13,
            SVCall = -5,
            PendSV = -2,
            SysTick = -1
        };
        using enum Exception;
    };

    struct Armv7MExceptions
    {
        using ArchitectureIrqs = Armv7MExceptions;

        enum class Exception : int
        {
            NMI = -14,
            HardFault = -13,
            MemFault = -12,
            BusFault = -11,
            UsageFault = -10,
            SVCall = -5,
            DebugMon = -4,
            PendSV = -2,
            SysTick = -1
        };
        using enum Exception;
    };

    struct Armv8MBaselineExceptions
    {
        using ArchitectureIrqs = Armv8MBaselineExceptions;

        enum class Exception : int
        {
            NMI = -14,
            HardFault = -13,
            SVCall = -5,
            PendSV = -2,
            SysTick = -1
        };
        using enum Exception;
    };

    struct Armv8MMainlineExceptions
    {
        using ArchitectureIrqs = Armv8MMainlineExceptions;

        enum class Exception : int
        {
            NMI = -14,
            HardFault = -13,
            MemFault = -12,
            BusFault = -11,
            UsageFault = -10,
            SecureFault = -9,
            SVCall = -5,
            DebugMon = -4,
            PendSV = -2,
            SysTick = -1
        };
        using enum Exception;
    };

    struct ExceptionFeatures
    {
        bool SysTick = true;
        bool DebugMon = true;
        bool SecureFault = false;  // A Secure vector table with the Security Extension.
    };

    template<typename IrqCatalog, std::size_t ExternalIrqCount = 0,
             ExceptionFeatures Features = {}, std::size_t Alignment = 0>
    struct ArchitectureTraits : vector_table::VectorTableLayout<ExternalIrqCount, Alignment>, IrqCatalog
    {
        using Irqs = IrqCatalog;
        using CoreIrq = typename Irqs::Exception;

        static constexpr bool supports_core_irq(CoreIrq irq)
        {
            switch (static_cast<int>(irq))
            {
                case static_cast<int>(Armv8MMainlineExceptions::SysTick): return Features.SysTick;
                case static_cast<int>(Armv8MMainlineExceptions::DebugMon): return Features.DebugMon;
                case static_cast<int>(Armv8MMainlineExceptions::SecureFault): return Features.SecureFault;
                default: return true;
            }
        }
    };

    template<typename DeviceIrqs, std::size_t ExternalIrqCount,
             ExceptionFeatures Features = {}, std::size_t Alignment = 0>
    struct DeviceTraits : ArchitectureTraits<typename DeviceIrqs::ArchitectureIrqs,
                                              ExternalIrqCount, Features, Alignment>
    {
        using DeviceIrq = typename DeviceIrqs::Peripheral;
    };

    template<typename IrqCatalog>
    using CoreTraits = ArchitectureTraits<IrqCatalog, 0, {}, 512>;
}

using CM0Traits = startup::arm::CoreTraits<startup::arm::Armv6MExceptions>;
using CM0PlusTraits = startup::arm::CoreTraits<startup::arm::Armv6MExceptions>;
using CM1Traits = startup::arm::CoreTraits<startup::arm::Armv6MExceptions>;
using CM3Traits = startup::arm::CoreTraits<startup::arm::Armv7MExceptions>;
using CM4Traits = startup::arm::CoreTraits<startup::arm::Armv7MExceptions>;
using CM7Traits = startup::arm::CoreTraits<startup::arm::Armv7MExceptions>;
using CM23Traits = startup::arm::CoreTraits<startup::arm::Armv8MBaselineExceptions>;
using CM33Traits = startup::arm::CoreTraits<startup::arm::Armv8MMainlineExceptions>;
using CM35PTraits = startup::arm::CoreTraits<startup::arm::Armv8MMainlineExceptions>;
using CM42Traits = startup::arm::CoreTraits<startup::arm::Armv8MMainlineExceptions>;
using CM52Traits = startup::arm::CoreTraits<startup::arm::Armv8MMainlineExceptions>;
using CM55Traits = startup::arm::CoreTraits<startup::arm::Armv8MMainlineExceptions>;
using CM85Traits = startup::arm::CoreTraits<startup::arm::Armv8MMainlineExceptions>;
