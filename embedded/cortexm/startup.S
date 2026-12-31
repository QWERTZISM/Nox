/* SPDX-License-Identifier: MIT
 * Item 19 workstream D: TRUSTED STARTUP for LM3S6965
 * (QEMU lm3s6965evb only; no physical-board claim).
 * Vector table, .data copy, .bss zero, SysTick trampoline
 * and semihosting exit. Nox `interrupt function` is
 * x86_64-only today, so exception entry/exit is the
 * hardware's (stacked registers) plus this tail branch;
 * the handler body (nx_demo_timer_isr) is Nox and returns
 * with bx lr to the EXC_RETURN value in lr.
 * The same startup links the C comparison firmware, so
 * size differences are language/codegen, not startup. */
    .syntax unified
    .cpu cortex-m4
    .thumb

    .section .isr_vector,"a",%progbits
    .global __isr_vector
__isr_vector:
    .word 0x20010000          /* initial SP: top of 64K SRAM */
    .word Reset_Handler
    .word Default_Handler     /* NMI */
    .word Default_Handler     /* HardFault */
    .word Default_Handler     /* MemManage */
    .word Default_Handler     /* BusFault */
    .word Default_Handler     /* UsageFault */
    .word 0, 0, 0, 0
    .word Default_Handler     /* SVCall */
    .word Default_Handler     /* DebugMon */
    .word 0
    .word Default_Handler     /* PendSV */
    .word SysTick_Handler     /* SysTick (vector 15) */

    .text
    .thumb_func
    .global Reset_Handler
Reset_Handler:
    /* copy .data from flash (_sidata) to RAM */
    ldr r0, =_sidata
    ldr r1, =_sdata
    ldr r2, =_edata
1:  cmp r1, r2
    bhs 2f
    ldr r3, [r0], #4
    str r3, [r1], #4
    b 1b
2:  /* zero .bss */
    ldr r1, =_sbss
    ldr r2, =_ebss
    movs r3, #0
3:  cmp r1, r2
    bhs 4f
    str r3, [r1], #4
    b 3b
4:  bl nx_firmware_main
    /* semihosting SYS_EXIT(ADP_Stopped_ApplicationExit) */
    movs r0, #0x18
    ldr r1, =0x20026
    bkpt 0xAB
5:  b 5b

    .thumb_func
    .global SysTick_Handler
SysTick_Handler:
    b nx_demo_timer_isr

    .thumb_func
    .global Default_Handler
Default_Handler:
    b Default_Handler

    .section .note.GNU-stack,"",%progbits
