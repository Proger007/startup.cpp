#pragma once

#include "MCXA156Traits.h"
#include "MCXA156System.h"
#include "VectorTable.h"
#include "Sections.h"
#include "Base.h"

#include "mcxa156_handler_dummy.h"

extern uintptr_t _estack; // NOLINT(*-reserved-identifier)

// Standard .data
extern uint32_t _sidata, _sdata, _edata;
// Standard .bss
extern uint32_t _sbss, _ebss;
// Static constructors
extern startup::sections::FuncPtr __preinit_array_start, __preinit_array_end;
extern startup::sections::FuncPtr __init_array_start, __init_array_end;


struct FRDM_MCXA156
{
    using CoreTraits = MCXA156Traits;

    using VectorTable = startup::vector_table::Table<
        CoreTraits,
        &_estack,
        Reset_Handler,
        Default_Handler,
        startup::vector_table::IsrBind<MCXA156IRQn::CTIMER0, CTIMER0_Handler>>;

    using bss = startup::sections::VmaSection<&_sbss, &_ebss>;
    using data = startup::sections::LmaVmaSection<&_sidata, &_sdata, &_edata>;
    using preinit_array = startup::sections::CallableSection<&__preinit_array_start, &__preinit_array_end>;
    using init_array = startup::sections::CallableSection<&__init_array_start, &__init_array_end>;

    using InitSequence = startup::sections::Runner<
        startup::sections::Hook<soc::nxp::mcxa156::system::System::InitEarly>,
        startup::sections::Zero<bss>,
        startup::sections::Copy<data>,
        startup::sections::Call<preinit_array>,
        startup::sections::Call<init_array>
    >;
};

using Board = FRDM_MCXA156;
