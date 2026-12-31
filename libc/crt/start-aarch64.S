// SPDX-License-Identifier: MIT
// Bundled crt startup (0.88), original. Linux aarch64:
// __libc_start_main(main, argc, argv, init, fini, rtld_fini,
// stack_end) per AAPCS64; x29/x30 cleared.
    .text
    .globl _start
    .type _start,@function
_start:
    mov x5, x0
    mov x29, #0
    mov x30, #0
    ldr x1, [sp]
    add x2, sp, #8
    adrp x0, main
    add x0, x0, :lo12:main
    adrp x3, nix_crt_init
    add x3, x3, :lo12:nix_crt_init
    adrp x4, nix_crt_fini
    add x4, x4, :lo12:nix_crt_fini
    mov x6, sp
    bl __libc_start_main
    brk #0
    .size _start, .-_start
    .section .note.GNU-stack,"",@progbits
