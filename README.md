# Startup.cpp - a declarative startup model for Cortex-M microcontrollers

Purely modern C++ (C++20 and higher) startup covering early bringup of Cortex-M microcontrollers from the reset up to calling main().

## **Description** 

The model represents a portable and explicit startup implementation with compile-time checks. It can be used as a drop-in replacement of vendors' ad-hoc startup_xxx.s/.c files.

### **Functionality**

- Generating a vector table according to Arm specification.
  * Uses MCU specific traits for direct mapping between the selected MCU IRQn and the project ISR handler.
  * Checks for valid IRQn slots and IRQn duplicates.
  * Suitable for both default reset location and relocated table.
- Early init hooks.
  * Customizable for various initialization stages.
  * Arm CMSIS compliant (SystemInit as a hook).
- Volatile memory initialization.
  * Default memory sections: bss, data.
  * Static constructors support (init_array etc).
  * Custom memory sections support: loadable, virtual memory; external memory, TCM.

### **Getting started**

To integrate the startup.cpp into a project, the following steps are required:

1. A project agnostic trait file containing a list of IRQn for the selected MCU.
   
   By default, it should be placed into `soc/` directory and added into the CMake file.

2. A project specific `board.h` containing the board definitions: the vector table, init hooks, memory sections.

   By default, it should be placed into `bsp/` directory and added into the CMake file.

   Below is an example of a `board.h` for nRF54L15 MCU:

    ```cpp
    #include "VectorTable.h" // A vector table generator
    #include "Sections.h" // Memory sections initializers
    #include "Base.h" // Declarations of main and Reset_Handler
    #include "nrf54L15System.h" // SystemInit declaration
    #include "nrf54L15Traits.h" // A list of IRQn
    
    #include "nrf54_handlers_list.h" // Declarations of ISR handlers  
    
    extern uintptr_t __StackTop; // The name is taken from the .ld file
    
    // Standard .data from the linker script
    extern uint32_t __etext, __data_start__, __data_end__;
    // Standard .bss from the linker script
    extern uint32_t __bss_start__, __bss_end__;
    // Static constructors, placed inside .data (RAM) by nrf_common.ld: call them only after Copy<data>
    extern startup::sections::FuncPtr __preinit_array_start, __preinit_array_end;
    extern startup::sections::FuncPtr __init_array_start, __init_array_end;
    
    
    struct nRF54L15DK
    {
      using CoreTraits = nRF54L15Traits; // optional, can be used directly in VectorTable
    
      // A vector table type, the name `VectorTable` is mandatory
      using VectorTable = startup::vector_table::Table<
        CoreTraits, // Number of IRQs and the table alignment
        &__StackTop, // [0] Stack Top value
        Reset_Handler, // [1] Reset handler
        Default_Handler, // A handler to be used for any IRQ not binded anywhere
        // A list of Isr bindings, i.e. mappings between IRQn and the interrupt handler
        // Interrupt handler names can be mangled
        startup::vector_table::IsrBind<nRF54L15IRQn::TIMER00, TIMER00_Handler>  
        >;
    
      // Required for SystemInit, can be omitted
      using System = soc::nordic::nrf54l15::system::System;
    
      // A list of memory sections to initialize and static constructor calls
      using bss = startup::sections::VmaSection<&__bss_start__, &__bss_end__>;
      using data = startup::sections::LmaVmaSection<&__etext, &__data_start__, &__data_end__>;
      using preinit_array = startup::sections::CallableSection<&__preinit_array_start, &__preinit_array_end>;
      using init_array = startup::sections::CallableSection<&__init_array_start, &__init_array_end>;
    
      // A sequence type, the name `SectionsInitSequence` is mandatory
      using SectionsInitSequence = startup::sections::Runner<
        startup::sections::Zero<bss>,
        startup::sections::Copy<data>,
        startup::sections::Call<preinit_array>,
        startup::sections::Call<init_array>
      >;
    };
    
    // a type `Board` is mandatory for the startup source
    using Board = nRF54L15DK;
    ```
   
