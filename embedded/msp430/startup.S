/* SPDX-License-Identifier: MIT
 * Item 19 workstream D: MSP430G2553 minimal startup,
 * OBJECT/LINK PROOF ONLY. Never run: no MSP430 emulator
 * is provisioned, and the link currently fails on
 * __mspabi_* libcalls with no provider (no gcc-msp430 in
 * Ubuntu noble, item19-C). Kept so the failure is exact
 * and reproducible, not hand-waved. */
    .text
    .global _start
_start:
    mov #0x0400, SP        /* top of 512B RAM (0x0200-0x03FF) */
    call #nx_firmware_main
1:  jmp 1b

    .section .vectors,"a",%progbits
    .org 0x12              /* 0xFFF2 TA0 CCR0 vector slot */
    .word nx_demo_timer_isr
    .org 0x1E              /* 0xFFFE reset vector slot */
    .word _start
