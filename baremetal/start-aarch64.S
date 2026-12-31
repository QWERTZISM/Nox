/* AArch64 virt: entered at 0x40000000, MMU off. */
.section .text.start,"ax"
.globl _start
_start:
    ldr x0, =stack_top
    mov sp, x0
    ldr x0, =bss_begin
    ldr x1, =bss_end
1:  cmp x0, x1
    b.hs 2f
    str xzr, [x0], #8
    b 1b
2:  bl nx_kernel
    cmp w0, #36
    b.ne 3f
    mov x0, #0x20
    ldr x1, =exit_block
    hlt 0xf000
3:  wfi
    b 3b
.section .rodata,"a"
.balign 8
exit_block: .quad 0x20026
            .quad 0
.section .bss,"aw",@nobits
.balign 16
.skip 16384
stack_top:
