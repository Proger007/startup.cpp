/* MCXA156: 1 MB of flash, 120 KB of contiguous SRAM. SRAM X (8 KB at 0x04000000) is not used. */

ENTRY(Reset_Handler)

MEMORY
{
  FLASH (rx)  : ORIGIN = 0x00000000, LENGTH = 1024K
  RAM   (rwx) : ORIGIN = 0x20000000, LENGTH = 120K
}

/* Highest address of the stack */
_estack = ORIGIN(RAM) + LENGTH(RAM);
/* _start of newlib sets the stack pointer to __stack, or to 0x80000 without it */
PROVIDE(__stack = _estack);

/* The link fails if less than this is left for the stack */
_Min_Stack_Size = 0x400;

/* SRAM with ECC, SystemInit writes it before the first read */
__ecc_ram_start = ORIGIN(RAM);
__ecc_ram_end = ORIGIN(RAM) + 8K;

SECTIONS
{
  /* The core reads the stack pointer and the reset vector from the start of FLASH */
  .isr_vector :
  {
    __vector_table_start = .;
    KEEP(*(.isr_vector))
  } >FLASH
  ASSERT(__vector_table_start == ORIGIN(FLASH), "The vector table must be at the start of FLASH")

  .text :
  {
    *(.text*)
    KEEP(*(.init))
    KEEP(*(.fini))
    *(.rodata*)
    KEEP(*(.eh_frame*))
  } >FLASH

  .ARM.extab : { *(.ARM.extab* .gnu.linkonce.armextab.*) } >FLASH
  .ARM.exidx :
  {
    __exidx_start = .;
    *(.ARM.exidx* .gnu.linkonce.armexidx.*)
    __exidx_end = .;
  } >FLASH

  .preinit_array :
  {
    . = ALIGN(4);
    PROVIDE_HIDDEN(__preinit_array_start = .);
    KEEP(*(.preinit_array*))
    PROVIDE_HIDDEN(__preinit_array_end = .);
  } >FLASH
  .init_array :
  {
    . = ALIGN(4);
    PROVIDE_HIDDEN(__init_array_start = .);
    KEEP(*(SORT_BY_INIT_PRIORITY(.init_array.*)))
    KEEP(*(.init_array))
    PROVIDE_HIDDEN(__init_array_end = .);
  } >FLASH
  .fini_array :
  {
    . = ALIGN(4);
    PROVIDE_HIDDEN(__fini_array_start = .);
    KEEP(*(SORT_BY_INIT_PRIORITY(.fini_array.*)))
    KEEP(*(.fini_array))
    PROVIDE_HIDDEN(__fini_array_end = .);
  } >FLASH

  .data : ALIGN(8)
  {
    _sdata = .;
    *(.data*)
    . = ALIGN(4);
    _edata = .;
  } >RAM AT> FLASH
  _sidata = LOADADDR(.data);

  .bss (NOLOAD) : ALIGN(8)
  {
    _sbss = .;
    __bss_start__ = .;
    *(.bss*)
    *(COMMON)
    . = ALIGN(4);
    _ebss = .;
    __bss_end__ = .;
  } >RAM

  /* Heap start, and a check that the stack fits */
  ._user_heap_stack (NOLOAD) : ALIGN(8)
  {
    PROVIDE(end = .);
    PROVIDE(_end = .);
    . = . + _Min_Stack_Size;
  } >RAM
}
