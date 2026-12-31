// SPDX-License-Identifier: MIT
// Bundled crt startup (0.88), original. Linux riscv64 lp64d:
// __libc_start_main(main, argc, argv, init, fini, rtld_fini,
// stack_end) in a0-a6.
    .text
    .globl _start
    .type _start,@function
_start:
    mv a5, a0
    mv fp, zero
    mv ra, zero
    ld a1, 0(sp)
    addi a2, sp, 8
    lla a0, main
    lla a3, nix_crt_init
    lla a4, nix_crt_fini
    mv a6, sp
    call __libc_start_main
    ebreak
    .size _start, .-_start
    .section .note.GNU-stack,"",@progbits
