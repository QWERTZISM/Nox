/* ARMv7 virt: entered at 0x40000000, MMU off, hard-float VFP. */
.section .text.start,"ax"
.globl _start
_start:
    ldr sp, =stack_top
    ldr r0, =bss_begin
    ldr r1, =bss_end
    mov r2, #0
1:  cmp r0, r1
    bhs 2f
    str r2, [r0], #4
    b 1b
2:  bl nx_kernel
    cmp r0, #36
    bne 3f
    mov r0, #0x20
    ldr r1, =exit_block
    svc 0x123456
3:  wfi
    b 3b
.section .rodata,"a"
.balign 4
exit_block: .word 0x20026
            .word 0
.section .bss,"aw",%nobits
.balign 8
.skip 16384
stack_top:
