/* Minimal SystemInit for MCXA156, just enough to reach main(). Clocks stay at the reset defaults.
 * It runs before .data and .bss are initialized: do not use global variables here. */

#include "system_mcxa156.h"

#include <stdint.h>

#define SCB_VTOR  (*(volatile uint32_t *) 0xE000ED08U)
#define SCB_CPACR (*(volatile uint32_t *) 0xE000ED88U)

extern const uint32_t __vector_table_start[]; /* linker script */
extern uint32_t __ecc_ram_start[], __ecc_ram_end[];

void SystemInit(void)
{
    SCB_VTOR = (uint32_t) __vector_table_start;

    /* CP10 and CP11 full access: FPU */
    SCB_CPACR |= 0xFU << 20;
    __asm volatile("dsb\n isb" ::: "memory");

    /* The first 8 KB of SRAM have ECC, its state is random after power-on. Write them before the first read,
     * 16 bytes at a time as the NXP startup does. The stack is at the end of RAM, outside of this area. */
    uint32_t *address = __ecc_ram_start;
    __asm volatile(
        "movs r2, #0            \n"
        "movs r3, #0            \n"
        "movs r4, #0            \n"
        "movs r5, #0            \n"
        "1:                     \n"
        "stmia %0!, {r2-r5}     \n"
        "cmp %0, %1             \n"
        "bcc 1b                 \n"
        : "+r"(address)
        : "r"(__ecc_ram_end)
        : "r2", "r3", "r4", "r5", "cc", "memory");

    /* The boot ROM starts the application with interrupts masked (PRIMASK = 1). All of them are still disabled
     * in the NVIC here, so nothing can fire before .data and .bss are ready. */
    __asm volatile("cpsie i" ::: "memory");
}
