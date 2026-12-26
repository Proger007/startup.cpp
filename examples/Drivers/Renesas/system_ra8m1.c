/* Minimal SystemInit for RA8M1, just enough to reach main(). Clocks stay at the reset defaults, caches stay off.
 * It runs before .data and .bss are initialized: do not use global variables here. */

#include "system_ra8m1.h"

#include <stdint.h>

#define SCB_VTOR  (*(volatile uint32_t *) 0xE000ED08U)
#define SCB_CPACR (*(volatile uint32_t *) 0xE000ED88U)

extern const uint32_t __vector_table_start[]; /* linker script */

void SystemInit(void)
{
    SCB_VTOR = (uint32_t) __vector_table_start;

    /* CP10 and CP11 full access: FPU and Helium (MVE). The compiler can use MVE for plain copy loops too. */
    SCB_CPACR |= 0xFU << 20;
    __asm volatile("dsb\n isb" ::: "memory");
}
