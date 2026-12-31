// SPDX-License-Identifier: MIT
// Bundled crt startup (0.88), original. Linux x86_64 SysV entry:
// rdx holds the dynamic linker's finalizer, [rsp] is argc,
// rsp+8 is argv. Call __libc_start_main(main, argc, argv, init,
// fini, rtld_fini, stack_end) with a 16-byte aligned stack.
// Works for glibc and musl (both export __libc_start_main).
    .text
    .globl _start
    .type _start,@function
_start:
    xorl %ebp, %ebp
    movq %rdx, %r9
    popq %rsi
    movq %rsp, %rdx
    andq $-16, %rsp
    pushq %rax
    pushq %rsp
    leaq nix_crt_fini(%rip), %r8
    leaq nix_crt_init(%rip), %rcx
    leaq main(%rip), %rdi
    call __libc_start_main
    hlt
    .size _start, .-_start
    .section .note.GNU-stack,"",@progbits
