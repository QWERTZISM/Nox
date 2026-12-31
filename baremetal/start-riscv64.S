/* RISC-V virt: entered at 0x80000000 in M-mode, interrupts off. */
.section .text.start,"ax"
.globl _start
_start:
    la sp, stack_top
    la t0, bss_begin
    la t1, bss_end
1:  bgeu t0, t1, 2f
    sd zero, 0(t0)
    addi t0, t0, 8
    j 1b
2:  call nx_kernel
    li t0, 36
    bne a0, t0, 3f
    li t0, 0x100000
    li t1, 0x5555
    sw t1, 0(t0)
3:  wfi
    j 3b
.section .bss,"aw",@nobits
.balign 16
.skip 16384
stack_top:
