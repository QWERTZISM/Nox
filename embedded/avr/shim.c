/* SPDX-License-Identifier: MIT
 * Item 19 workstream D: TRUSTED SHIM for the ATmega328P
 * firmware (simavr-verified only, no physical-board claim).
 *
 * Everything the Nox object cannot express today lives
 * here and only here:
 *  - main(): avr-libc startup (__do_copy_data /
 *    __do_clear_bss, stack setup) runs before main and
 *    copies .data/.rodata from flash to SRAM, which is
 *    what makes Nox string/panic constants readable on
 *    this Harvard part. main then calls the Nox entry.
 *  - TIMER1_COMPA vector trampoline: Nox `interrupt
 *    function` is x86_64-only today, so the vector entry,
 *    register saving and reti are avr-gcc's ISR machinery;
 *    the handler body (nx_demo_timer_isr) is Nox.
 *  - abort(): the panic trap on AVR lowers to an abort
 *    libcall. The Nox panic handler already reported and
 *    halted; if control ever reaches abort, stop here
 *    with interrupts off instead of returning.
 * Nox symbols are nx_<name> (checked arithmetic, HAL and
 * demo logic are all in the Nox object). */
#include <avr/interrupt.h>

extern void nx_firmware_main(void);
extern void nx_demo_timer_isr(void);

int main(void)
{
    nx_firmware_main();
    for (;;) {
    }
    return 0;
}

ISR(TIMER1_COMPA_vect)
{
    nx_demo_timer_isr();
}

void abort(void)
{
    cli();
    for (;;) {
    }
}
