#include "CortexMTraits.h"
#include "STM32F4xxTraits.h"
#include "VectorTable.h"
#include "nrf54L15Traits.h"

using startup::vector_table::IsrBind;
using startup::vector_table::Table;

std::uintptr_t stack_top;
void reset() {}
void fallback() {}
void handler() {}

template<typename Traits, typename... Bindings>
constexpr auto vectors = Table<Traits, &stack_top, reset, fallback, Bindings...>::generate(
    std::make_index_sequence<Traits::VectorTableSize>{});

using NordicVectors = nRF54L15Traits;
using StVectors = STM32F4xxTraits;
using NordicNonSecure = startup::arm::DeviceTraits<nRF54L15IRQn, 270>;

#if defined(FOREIGN_DEVICE)
static_assert(vectors<NordicVectors, IsrBind<STM32F4xxIRQn::TIM2, handler>>[44].handler == handler);
#elif defined(WRONG_CORE)
static_assert(vectors<CM23Traits, IsrBind<CM33Traits::UsageFault, handler>>[6].handler == handler);
#elif defined(UNAVAILABLE_EXCEPTION)
static_assert(vectors<NordicNonSecure, IsrBind<nRF54L15IRQn::SecureFault, handler>>[7].handler == handler);
#elif defined(RAW_INTEGER)
static_assert(vectors<NordicVectors, IsrBind<85, handler>>[101].handler == handler);
#elif defined(DUPLICATE_ALIAS)
static_assert(vectors<StVectors, IsrBind<STM32F4xxIRQn::PVD, handler>,
                      IsrBind<STM32F4xxIRQn::EXTI16, handler>>[17].handler == handler);
#elif defined(OUT_OF_RANGE)
static_assert(vectors<NordicVectors, IsrBind<static_cast<nRF54L15IRQn::Peripheral>(270), handler>>.size() == 286);
#elif defined(RESET_SLOT)
static_assert(vectors<NordicVectors, IsrBind<static_cast<CM33Traits::CoreIrq>(-15), handler>>.size() == 286);
#else
static_assert(CM4Traits::VectorTableSize == 16 && CM4Traits::VectorTableAlignment == 512);
static_assert(CM33Traits::VectorTableSize == 16 && CM33Traits::VectorTableAlignment == 512);
static_assert(std::same_as<CM0Traits::CoreIrq, CM0PlusTraits::CoreIrq>);
static_assert(std::same_as<CM0Traits::CoreIrq, CM1Traits::CoreIrq>);
static_assert(std::same_as<CM4Traits::CoreIrq, CM3Traits::CoreIrq>);
static_assert(std::same_as<CM4Traits::CoreIrq, CM7Traits::CoreIrq>);
static_assert(!std::same_as<CM23Traits::CoreIrq, CM33Traits::CoreIrq>);
static_assert(std::same_as<CM33Traits::CoreIrq, CM35PTraits::CoreIrq>);
static_assert(std::same_as<CM33Traits::CoreIrq, CM42Traits::CoreIrq>);
static_assert(std::same_as<CM33Traits::CoreIrq, CM52Traits::CoreIrq>);
static_assert(std::same_as<CM33Traits::CoreIrq, CM55Traits::CoreIrq>);
static_assert(std::same_as<CM33Traits::CoreIrq, CM85Traits::CoreIrq>);
static_assert(StVectors::VectorTableSize == 102 && NordicVectors::VectorTableSize == 286);
#if UINTPTR_MAX == UINT32_MAX
static_assert(StVectors::VectorTableAlignment == 512);
static_assert(NordicVectors::VectorTableAlignment == 2048);
#endif

constexpr auto nordic = vectors<NordicVectors,
    IsrBind<nRF54L15IRQn::TIMER00, handler>,
    IsrBind<nRF54L15IRQn::SecureFault, handler>>;
static_assert(nordic[0].stack_pointer == &stack_top);
static_assert(nordic[1].handler == reset);
static_assert(nordic[7].handler == handler);
static_assert(nordic[44].handler == fallback);
static_assert(nordic[101].handler == handler);
static_assert(nRF54L15IRQn::RRAMC == nRF54L15IRQn::RRAM);

constexpr auto st = vectors<StVectors, IsrBind<STM32F4xxIRQn::TIM2, handler>,
    IsrBind<CM7Traits::SysTick, handler>>;
static_assert(st[15].handler == handler);
static_assert(st[44].handler == handler);
static_assert(st[101].handler == fallback);

// An existing combined CMSIS enum can be registered explicitly for both domains.
enum CmsisIrq { systick = -1, timer = 0 };
struct CmsisTraits : startup::vector_table::VectorTableLayout<1>
{
    using CoreIrq = CmsisIrq;
    using DeviceIrq = CmsisIrq;
};
constexpr auto cmsis = vectors<CmsisTraits, IsrBind<systick, handler>, IsrBind<timer, handler>>;
static_assert(cmsis[15].handler == handler && cmsis[16].handler == handler);

struct EmptyTraits
{
    static constexpr std::size_t VectorTableSize = 2;
    static constexpr std::size_t VectorTableAlignment = 128;
};
static_assert(vectors<EmptyTraits>[1].handler == reset);
#endif
