#pragma once

#include "R7FA8M1AHTraits.h"
#include "RA8M1System.h"
#include "VectorTable.h"
#include "Sections.h"
#include "Base.h"

#include "ra8m1_handler_dummy.h"

extern uintptr_t _estack; // NOLINT(*-reserved-identifier)

// Standard .data
extern uint32_t _sidata, _sdata, _edata;
// Standard .bss
extern uint32_t _sbss, _ebss;
// Static constructors
extern startup::sections::FuncPtr __preinit_array_start, __preinit_array_end;
extern startup::sections::FuncPtr __init_array_start, __init_array_end;


struct EK_RA8M1
{
    using CoreTraits = R7FA8M1AHTraits;

    using VectorTable = startup::vector_table::Table<
        CoreTraits,
        &_estack,
        Reset_Handler,
        Default_Handler,
        // IELSR0-IELSR95 are generic slots: the ICU links a peripheral event to a slot with ICU.IELSRn.
        // The binding only fills the vector, the driver has to write IELSR0 to get interrupts here.
        startup::vector_table::IsrBind<R7FA8M1AHIRQn::IELSR0, IELSR0_Handler>>;

    using bss = startup::sections::VmaSection<&_sbss, &_ebss>;
    using data = startup::sections::LmaVmaSection<&_sidata, &_sdata, &_edata>;
    using preinit_array = startup::sections::CallableSection<&__preinit_array_start, &__preinit_array_end>;
    using init_array = startup::sections::CallableSection<&__init_array_start, &__init_array_end>;

    using InitSequence = startup::sections::Runner<
        startup::sections::Hook<soc::renesas::ra8m1::system::System::InitEarly>,
        startup::sections::Zero<bss>,
        startup::sections::Copy<data>,
        startup::sections::Call<preinit_array>,
        startup::sections::Call<init_array>
    >;
};

using Board = EK_RA8M1;
