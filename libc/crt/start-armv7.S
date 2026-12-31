// SPDX-License-Identifier: MIT
// Bundled crt startup (0.88), original. Linux armv7 hard-float:
// r0 at entry is the dynamic linker's finalizer, [sp] is argc.
// __libc_start_main(main, argc, argv, init, fini, rtld_fini,
// stack_end): r0-r3 plus three stack words, 8-byte aligned.
    .syntax unified
    .text
    .globl _start
    .type _start,%function
_start:
    mov fp, #0
    mov lr, #0
    mov r4, r0
    mov r5, sp
    ldr r1, [sp]
    add r2, sp, #4
    ldr r0, =main
    ldr r3, =nix_crt_init
    ldr ip, =nix_crt_fini
    sub sp, sp, #16
    str ip, [sp]
    str r4, [sp, #4]
    str r5, [sp, #8]
    bl __libc_start_main
    bkpt #0
    .size _start, .-_start
    .section .note.GNU-stack,"",%progbits
