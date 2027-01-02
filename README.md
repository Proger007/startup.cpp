# Startup.cpp - a declarative startup model for Cortex-M microcontrollers

[![CI](https://github.com/Proger007/startup.cpp/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Proger007/startup.cpp/actions/workflows/ci.yml)

Purely modern C++ (C++20 and higher) startup covering early bringup of Cortex-M microcontrollers from the reset up to calling main().

> **The project is unstable.** The API can change at any time without backward compatibility or migration support. Pin the submodule to a commit, and check `board.h` against this README when you update it.

## **Description** 

The model represents a portable and explicit startup implementation with compile-time checks. It can be used as a drop-in replacement of vendors' ad-hoc startup_xxx.s/.c files.

### **Functionality**

- Generating a vector table according to Arm specification.
  * Uses MCU specific traits for direct mapping between the selected MCU IRQn and the project ISR handler.
  * Checks IRQ ownership, exception availability, slot range, and duplicate bindings at compile time.
  * Suitable for both default reset location and relocated table.
- Init hooks.
  * Can be placed anywhere between the memory initialization steps, any number of them.
  * Arm CMSIS compliant (SystemInit as a hook).
- Volatile memory initialization.
  * Default memory sections: bss, data.
  * Static constructors support (init_array etc).
  * Custom memory sections support: loadable, virtual memory; external memory, TCM.
- Configurable program entry.
  * Calls main() directly by default.
  * Can start through the C library, or through a user-defined step (RTOS, framework, bootloader).

### **Getting started**

The project is a CMake `INTERFACE` library: `startup.cpp` is compiled as a part of an executable, with the flags of the executable. It requires C++20 and CMake 3.23 or higher.

1. Add the project as a submodule:

    ```sh
    git submodule add https://github.com/Proger007/startup.cpp.git external/startup.cpp
    ```

2. Link it to the executable:

    ```cmake
    add_subdirectory(external/startup.cpp)

    add_executable(app main.cpp handlers.cpp system_nrf54l.c)
    target_include_directories(app PRIVATE bsp soc drivers) # board.h, MCU traits, vendor headers
    target_link_options(app PRIVATE -nostartfiles)          # startup.cpp replaces crt0
    target_link_libraries(app PRIVATE startup::startup)
    startup_link(app bsp/nrf54_xxaa.ld bsp/nrf_common.ld)   # optional helper: linker script and a map file
    ```

   The first script is passed to the linker. List the scripts it includes after it, so that the executable is relinked when they change.

   `startup_link()` also finds the name of the vector table section in the script, which needs Python 3.9 or higher. See [Vector table section](#vector-table-section) for the other ways to set it.

   Link `startup::startup` directly to executables, not through another library. Several executables in one build can use different boards.

   Remove the vendor's startup_xxx.s/.c from the build.

3. Provide a project agnostic trait file containing a list of IRQn for the selected MCU.

   Include `CortexMTraits.h` for core traits such as `CM4Traits` and `CM33Traits`. The traits expose core exceptions directly, for example `CM33Traits::SysTick`. A device's IRQ class inherits the core catalog via `CM33Traits::Irqs` and adds a scoped `Peripheral` enum. For example, `nRF54L15IRQn::SysTick` comes from the Cortex-M33 catalog, and `nRF54L15IRQn::TIMER00` comes from the device. See `examples/soc` for complete STM32F411 and nRF54L15 definitions.

   The trait file can be generated from the SVD file of the MCU, see [Generating traits from an SVD file](#generating-traits-from-an-svd-file).

   Use `startup::arm::DeviceTraits<DeviceIrqs, ExternalIrqCount>` to calculate the table size and alignment. The external count covers the entire slot span, including gaps. Pass `ExceptionFeatures` as the third template argument for device or image capabilities, such as enabling `SecureFault` for a Secure vector table. The fourth argument overrides the calculated alignment.

   Custom traits with bindings supply `CoreIrq` for the exception enum and `DeviceIrq` for the peripheral enum. They can define `static constexpr bool supports_core_irq(CoreIrq)` to check availability for the chosen vector table. For a fully custom board that uses the vendor IRQ definitions in place of the built-in catalogs, both aliases can refer to the same combined CMSIS IRQ enum.

   Bind core exceptions with `CM33Traits::SysTick` or `nRF54L15IRQn::SysTick`. Existing peripheral names such as `nRF54L15IRQn::TIMER00` keep their spelling. Use `CM33Traits::CoreIrq` or `nRF54L15IRQn::Peripheral` where code needs the enum type itself. An explicit cast can create an unnamed value of the correct enum, and the table still checks its domain, range, and configured exception availability.

4. Provide a project specific `board.h` containing the board definitions: the vector table, init hooks, memory sections. Its directory must be in the include path of the executable.

   When using the built-in IRQ catalogs, keep vendor device headers and CMSIS core headers out of `board.h` and its trait headers, including indirect includes. CMSIS macros such as `SysTick` collide with the catalog's exception names even when qualified. Include the device headers in driver or ISR source files that don't use the catalogs.

   Interrupt handlers must be bound explicitly with `IsrBind`. Defining a function with a vendor name, e.g. `TIM2_IRQHandler`, is not enough: an interrupt without a binding goes to `Default_Handler`.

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
    
      // A list of memory sections to initialize and static constructor calls
      using bss = startup::sections::VmaSection<&__bss_start__, &__bss_end__>;
      using data = startup::sections::LmaVmaSection<&__etext, &__data_start__, &__data_end__>;
      using preinit_array = startup::sections::CallableSection<&__preinit_array_start, &__preinit_array_end>;
      using init_array = startup::sections::CallableSection<&__init_array_start, &__init_array_end>;
    
      // Everything that runs before the entry, in this order. The name `InitSequence` is mandatory
      using InitSequence = startup::sections::Runner<
        startup::sections::Zero<bss>,
        startup::sections::Copy<data>,
        startup::sections::Hook<SystemInit>,
        startup::sections::Call<preinit_array>,
        startup::sections::Call<init_array>
      >;
    };
    
    // a type `Board` is mandatory for the startup source
    using Board = nRF54L15DK;
    ```

### **What the upper project provides**

The library does not set any CPU, optimization or C library flags.

| Input | How to provide |
|---|---|
| `board.h` | Include path of the executable |
| Linker script | `startup_link()` or your own link options |
| Vector table section name | Found by `startup_link()`, or see [Vector table section](#vector-table-section) |
| CPU/FPU flags, optimization, LTO, C library | Compile and link options, or a toolchain file |
| Vendor headers, defines, `SystemInit`, ISR handlers | Sources and options of the executable |

**`-fno-builtin` is up to the project.** Without it GCC may replace the copy/zero loops with calls to `memcpy`/`memset`. It is fine when these functions are in flash. If they are placed in RAM, they would be called before they are copied there, so add `-fno-builtin` or `-fno-tree-loop-distribute-patterns`.

### **Vector table section**

`startup.cpp` puts the vector table into an input section, and the linker script places this section at the start of the flash, e.g. `KEEP(*(.isr_vector))`. The names must be the same. **With different names the image is linked without the vector table, and the linker reports nothing.**

The name is selected for every executable, the first match wins:

| Source | How to use |
|---|---|
| Explicit name, one executable | `set_property(TARGET app PROPERTY STARTUP_VECTOR_SECTION .vectors)` |
| Explicit name, all executables | `STARTUP_VECTOR_SECTION` variable, set before `add_subdirectory` or with `-D` |
| Explicit linker script | `startup_vector_section(app LDSCRIPT path/to/script.ld)` |
| Linker script of the executable | `startup_link(app script.ld)`, or `startup_vector_section(app)` if you use your own link options |

`startup_vector_section(app)` looks for `-T` (or `--script`) in the link options of the executable and in `CMAKE_EXE_LINKER_FLAGS`, and searches the same directories as the linker, `target_link_directories()` included. It does not see the options of linked libraries, and it can't evaluate generator expressions: use `LDSCRIPT` if the script is one. If a library directory is a generator expression and can change which file is read, CMake stops: set the name explicitly. The script is read when CMake configures the project, and again when it changes. CMake stops with an error if the name can't be found.

If nothing is selected, or without CMake, `startup.cpp` uses `.isr_vector` and prints a message. Define the macro to set the name by hand: `-DSTARTUP_VECTOR_SECTION='".vectors"'`.

The linker script is read by `tools/find_vector_section.py`, which can be used alone. It prints the name:

```sh
python3 tools/find_vector_section.py bsp/nrf54_xxaa.ld -L path/to/included/scripts
```

It follows `INCLUDE`, skips tables in RAM such as `.ram_vectors`, and stops with an error if it finds no section or several ones, e.g. `.fixed_vectors` and `.application_vectors` in Renesas scripts. The same happens if the script selects the section by a file name that may or may not be `startup.cpp`. Set the name explicitly then. Scripts for the C preprocessor (`#include`, `#define`) must be preprocessed first.

Run the tests with `python3 tests/test_find_vector_section.py` and `sh tests/check_vector_section.sh`. Pass `arm-none-eabi-g++` to the second one to build the examples too.

### **Init sequence**

`InitSequence` lists the steps between the reset and the entry. They run in the order they are listed, and all of them are optional.

| Operation | What it does |
|---|---|
| `Hook<function>` | Calls a `void()` function, e.g. `SystemInit` |
| `Copy<section>` | Copies a section from its load address |
| `Zero<section>` | Fills a section with zeros |
| `Call<table>` | Calls a table of functions, e.g. static constructors |
| `Runner<steps...>` | Runs a nested group of steps |

Vendors use different orders. ST calls `SystemInit` first, Nordic initializes the memory first:

```cpp
using namespace startup::sections;

using InitSequence = Runner<Hook<SystemInit>, Zero<bss>, Copy<data>, Call<init_array>>; // ST
using InitSequence = Runner<Zero<bss>, Copy<data>, Hook<SystemInit>, Call<init_array>>; // Nordic
```

A board with an external memory needs more steps:

```cpp
using InitSequence = Runner<
  Hook<SystemInit>,        // early silicon init
  Zero<bss>, Copy<data>,   // on-chip memory
  Hook<clock_init>,        // preliminary peripheral init
  Hook<sdram_init>,
  Zero<sdram_bss>, Copy<sdram_data>, // off-chip memory
  Call<preinit_array>, Call<init_array>
>;
```

A `Runner` is a step too, so a long sequence can be split into named groups. The board and the project keep their parts in separate headers:

```cpp
// board part: knows the silicon and the memories
struct BoardInit
{
  using OnChip = Runner<Hook<SystemInit>, Zero<bss>, Copy<data>>;
  using OffChip = Runner<Hook<sdram_init>, Zero<sdram_bss>, Copy<sdram_data>>;
};

// project part: the same for all boards. A board without an external memory uses OffChip = Runner<>
template<typename B>
using ProjectInit = Runner<
  typename B::OnChip,
  Hook<log_init>,
  typename B::OffChip,
  Call<preinit_array>, Call<init_array>
>;

// in the board structure
using InitSequence = ProjectInit<BoardInit>;
```

The tree is unfolded at compile time: the steps run depth-first, as if they were written in one list, and with optimization enabled nesting adds no code. The check for constructors that run twice with `CLibrary` looks into the nested groups.

Every step can occur only once in the whole tree, a repeated one is a compile error. The steps are compared by type: two different section types that describe the same addresses are not detected. To call a function several times on purpose, e.g. to feed a watchdog, wrap each call in a lambda: `Hook<[] { feed_watchdog(); }>`. Every lambda is a different step.

Rules for the hooks:

- A hook can use only the memory that is ready at its place. Before `Zero<bss>` and `Copy<data>` it must not use global variables: they are not initialized yet, and what it writes to them is lost.
- The initial stack must be in a memory that works right after the reset.
- If a hook or a function it calls is placed in RAM, copy that section first.
- The compiler does not move memory accesses across the steps. CPU barriers are up to the hook: use `DSB`/`ISB` after enabling a memory or changing the MPU.
- A hook must not run static constructors, use `Call<...>` for them.

A custom step is any type with `static void run()`.

### **Program entry**

`Reset_Handler` runs `InitSequence`, then the entry. The entry is selected with an optional `Entry` type in the board structure, see `core/Entry.h`.

1. **Direct call of main().** The default, `Entry` can be omitted. If main() returns, `Reset_Handler` stays in an endless loop.

2. **C library**, when its own start code is needed, e.g. for `exit` and `atexit`:

    ```cpp
    using Entry = startup::entry::CLibrary;
    // _start zeroes .bss and runs static constructors itself
    using InitSequence = startup::sections::Runner<
      startup::sections::Copy<data>,
      startup::sections::Hook<SystemInit>
    >;
    ```

   `_start` zeroes .bss after all the hooks, so everything they store there is lost.

   Link without `-nostartfiles` in this case. Leaving `Call<...>` in the sequence is a compile error, otherwise the constructors would run twice. A custom sequence or operation must declare `static constexpr bool CallsFunctions = false;` to be used with this entry.

   The linker script must provide the symbols used by the C library. For newlib these are `__stack` (the initial stack pointer), `__bss_start__`, `__bss_end__`, and `end` (the heap start). Without `__stack` newlib silently sets the stack pointer to `0x80000`.

3. **User-defined**, e.g. to start an RTOS:

    ```cpp
    struct RtosEntry
    {
      static constexpr bool RunsConstructors = false; // true if run() calls static constructors itself
      static void run() { kernel_start(); }
    };

    // in the board structure
    using Entry = RtosEntry;
    ```

   main() can be called later, e.g. from the first thread, with `startup::call_main()`.

   Note: a misspelled `Entry` name is not an error, main() is called directly then.

### **Generating traits from an SVD file**

`tools/svd2traits.py` creates `<Name>Traits.h` from a CMSIS-SVD file (`.svd` or `.xml`). It needs Python 3.9 or higher and no extra packages.

```sh
python3 tools/svd2traits.py path/to/STM32F411.svd path/to/output_folder
```

| Option | Meaning |
|---|---|
| `--name NAME` | Prefix of the generated types and of the file. The default is the device name from the SVD |
| `--irq NAME=N` | Adds an interrupt that the SVD misses or marks as reserved, e.g. `--irq FPU=81`. Can be repeated |
| `--irq-count N` | Number of external IRQ slots, if the SVD misses the last ones |
| `--secure-fault` | Enables `SecureFault`: the image boots in Secure state on a core with TrustZone |
| `--force` | Overwrites an existing header |
| `--help` | Prints the full help |

The script merges repeated interrupts, keeps different names of one IRQ number as aliases, skips `Reserved` entries (their slots are still counted), and turns names into valid C++ identifiers. It stops with an error on conflicting names or numbers, an unknown core, or a malformed file.

**Compare the result with the vendor device header.** SVD files are often incomplete. For example, the STM32F411 one has no `FPU` interrupt, and the nRF54L15 one has no `CLOCK_POWER`. That is why the traits of these two MCUs in `examples/soc` are written by hand.

`examples/svd` contains SVD files to try the script with:

```sh
python3 tools/svd2traits.py examples/svd/STM32F411.svd out
```

**These files are stripped.** Only the device name, the core and the interrupt list are kept from the vendor files, which is all that the script reads. They can't be used for a register view in a debugger: take the full SVD file from the MCU vendor for that.

Run the tests of the script with `python3 tests/test_svd2traits.py`.

### **Examples**

`examples/` contains a minimal application for four boards. It is built only when the project is top-level, or with `STARTUP_BUILD_EXAMPLES=ON`. `arm-none-eabi-gcc` must be in `PATH`.

```sh
cmake -B build -DCMAKE_TOOLCHAIN_FILE=examples/gcc-arm-none-eabi.cmake -DSTARTUP_BOARD=NucleoF411RE
cmake --build build
```

CI builds all four boards in a container with a pinned Arm GNU Toolchain, see `ci/Dockerfile`. To run the same build locally:

```sh
docker build -t startup-ci ci
docker run --rm -v "$PWD:/src:ro" -w /src startup-ci python3 ci/build.py
```

Run the compile-time vector table checks with `sh tests/check_vector_table.sh`. Pass `arm-none-eabi-g++` to run them with the example cross-compiler.

`sh tests/check_init_sequence.sh` checks the init sequence the same way. With a host compiler it also runs a sequence and checks the order of the steps.

| Option | Values |
|---|---|
| `STARTUP_BOARD` | `NucleoF411RE` (default), `nRF54L15DK`, `FRDM-MCXA156`, `EK-RA8M1` |
| `STARTUP_LIBC` | `nano` (default), `full`, `none` |
| `STARTUP_BUILTINS` | `OFF` (default) adds `-fno-builtin` |
| `STARTUP_LTO` | `OFF` (default), `ON` |
| `STARTUP_CRT0` | `OFF` (default), `ON` links the C library start files |

These options belong to the examples only and do not affect the upper project.

| Board | MCU | Traits |
|---|---|---|
| `NucleoF411RE` | STM32F411RE, Cortex-M4 | Written by hand |
| `nRF54L15DK` | nRF54L15, Cortex-M33 | Written by hand |
| `FRDM-MCXA156` | MCXA156, Cortex-M33 | Generated from `examples/svd/MCXA156.xml` with `--irq OR_IRQ1_TO_IRQ88=0` |
| `EK-RA8M1` | R7FA8M1AH, Cortex-M85 | Written from the hardware manual (R01UH0994EJ0140 Rev.1.40, Table 13.3) |

`FRDM-MCXA156` and `EK-RA8M1` need no vendor files to build. Their `SystemInit` is minimal: it sets `VTOR`, enables the FPU, and on MCXA156 initializes the SRAM with ECC and unmasks interrupts, which the boot ROM leaves masked. Clocks stay at the reset defaults. `EK-RA8M1` needs a GCC version that supports `-mcpu=cortex-m85`.

On MCXA156 the IRQ 0 is the OR of IRQ 1 to 88, as the reference manual (Rev. 7) says. The SVD file marks it as reserved. It becomes pending together with the interrupt of the peripheral, so enable either IRQ 0 or the individual interrupts, otherwise one event is handled twice.

On RA8M1 the interrupts `IELSR0`-`IELSR95` are generic slots, named after the ICU registers. A binding fills the vector only, a driver also has to link a peripheral event to the slot in the matching `IELSR` register.

To check a board, run `build/examples/blink.elf` with a debugger: `increment` and `blinky.period` must be `0x12345678`, and `counter` must change.
