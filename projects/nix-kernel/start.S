/* Minimal AArch64 asm glue for the pure-Nox demo kernel.
   Only what Nox cannot express: entry, exception vectors, system
   registers, MMU enable, and callee-saved context switch.
   All policy (UART, GIC, timer, allocator, paging tables, scheduler,
   shell) is in kernel.nx. Target: qemu -machine virt, EL1, MMU off
   at entry, RAM at 0x40000000. */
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

/* Exception vectors: only IRQ from current EL (SPx, offset 0x280)
   is handled; everything else parks. */
.balign 2048
.globl kern_vectors
kern_vectors:
    b kern_park
    .balign 128
    b kern_park
    .balign 128
    b kern_park
    .balign 128
    b kern_park
    .balign 128
    b kern_park
    .balign 128
    b kern_irq_entry
    .balign 128
    b kern_park
    .balign 128
    b kern_park
    .balign 128
    b kern_park
    .balign 128
    b kern_park
    .balign 128
    b kern_park
    .balign 128
    b kern_park
    .balign 128
    b kern_park
    .balign 128
    b kern_park
    .balign 128
    b kern_park
    .balign 128
    b kern_park
    .balign 128

.section .text,"ax"
.globl kern_park
kern_park:
    wfi
    b kern_park

.globl kern_irq_entry
kern_irq_entry:
    sub sp, sp, #256
    stp x0, x1, [sp, #0]
    stp x2, x3, [sp, #16]
    stp x4, x5, [sp, #32]
    stp x6, x7, [sp, #48]
    stp x8, x9, [sp, #64]
    stp x10, x11, [sp, #80]
    stp x12, x13, [sp, #96]
    stp x14, x15, [sp, #112]
    stp x16, x17, [sp, #128]
    stp x18, x19, [sp, #144]
    stp x20, x21, [sp, #160]
    stp x22, x23, [sp, #176]
    stp x24, x25, [sp, #192]
    stp x26, x27, [sp, #208]
    stp x28, x29, [sp, #224]
    mrs x0, elr_el1
    mrs x1, spsr_el1
    stp x0, x1, [sp, #240]
    bl nx_irq_handler
    ldp x0, x1, [sp, #240]
    msr elr_el1, x0
    msr spsr_el1, x1
    ldp x0, x1, [sp, #0]
    ldp x2, x3, [sp, #16]
    ldp x4, x5, [sp, #32]
    ldp x6, x7, [sp, #48]
    ldp x8, x9, [sp, #64]
    ldp x10, x11, [sp, #80]
    ldp x12, x13, [sp, #96]
    ldp x14, x15, [sp, #112]
    ldp x16, x17, [sp, #128]
    ldp x18, x19, [sp, #144]
    ldp x20, x21, [sp, #160]
    ldp x22, x23, [sp, #176]
    ldp x24, x25, [sp, #192]
    ldp x26, x27, [sp, #208]
    ldp x28, x29, [sp, #224]
    add sp, sp, #256
    eret

.globl kern_set_vbar
kern_set_vbar:
    msr vbar_el1, x0
    isb
    ret
.globl kern_vectors_addr
kern_vectors_addr:
    ldr x0, =kern_vectors
    ret
.globl kern_enable_irq
kern_enable_irq:
    msr daifclr, #2
    ret
.globl kern_disable_irq
kern_disable_irq:
    msr daifset, #2
    ret
.globl kern_timer_freq
kern_timer_freq:
    mrs x0, cntfrq_el0
    ret
.globl kern_timer_arm
kern_timer_arm:
    msr cntp_tval_el0, x0
    mov x0, #1
    msr cntp_ctl_el0, x0
    ret
.globl kern_heap_base
kern_heap_base:
    ldr x0, =heap_begin
    ret
.globl kern_task_stack_top
kern_task_stack_top:
    ldr x1, =task_stacks
    add x0, x0, #1
    lsl x0, x0, #14
    add x0, x1, x0
    ret
/* kern_switch(old_sp_addr, new_sp): save callee-saved, swap stacks. */
.globl kern_switch
kern_switch:
    sub sp, sp, #96
    stp x19, x20, [sp, #0]
    stp x21, x22, [sp, #16]
    stp x23, x24, [sp, #32]
    stp x25, x26, [sp, #48]
    stp x27, x28, [sp, #64]
    stp x29, x30, [sp, #80]
    mov x2, sp
    str x2, [x0]
    mov sp, x1
    ldp x19, x20, [sp, #0]
    ldp x21, x22, [sp, #16]
    ldp x23, x24, [sp, #32]
    ldp x25, x26, [sp, #48]
    ldp x27, x28, [sp, #64]
    ldp x29, x30, [sp, #80]
    add sp, sp, #96
    ret
/* kern_mmu_enable(ttbr): identity map built by Nox (1GiB blocks).
   MAIR: attr0 normal WB, attr1 device nGnRE. TCR: T0SZ=25 (39-bit
   VA, L1 start), 4KiB granule, inner-shareable WBWA. */
.globl kern_mmu_enable
kern_mmu_enable:
    mov x1, #0xff00
    msr mair_el1, x1
    ldr x1, =0x0000000200803519
    msr tcr_el1, x1
    msr ttbr0_el1, x0
    dsb sy
    tlbi vmalle1
    dsb sy
    isb
    mrs x1, sctlr_el1
    orr x1, x1, #1
    msr sctlr_el1, x1
    isb
    ret

.section .rodata,"a"
.balign 8
exit_block: .quad 0x20026
            .quad 0
.section .bss,"aw",@nobits
.balign 16
.skip 16384
stack_top:
.balign 16
task_stacks: .skip 49152
.balign 4096
.globl heap_begin
heap_begin: .skip 1048576
.section .note.GNU-stack,"",@progbits
.section .text,"ax"
.globl kern_entry_addr
kern_entry_addr:
    cmp x0, #0
    b.eq 1f
    cmp x0, #1
    b.eq 2f
    ldr x0, =nx_task_b
    ret
1:  ldr x0, =nx_task_a
    ret
2:  ldr x0, =nx_shell_task
    ret
.section .text,"ax"
.globl kern_set_sp
kern_set_sp:
    ldr x2, =kern_sp
    str x1, [x2, x0, lsl #3]
    ret
.globl kern_switch_ids
kern_switch_ids:
    sub sp, sp, #96
    stp x19, x20, [sp, #0]
    stp x21, x22, [sp, #16]
    stp x23, x24, [sp, #32]
    stp x25, x26, [sp, #48]
    stp x27, x28, [sp, #64]
    stp x29, x30, [sp, #80]
    ldr x2, =kern_sp
    mov x3, sp
    str x3, [x2, x0, lsl #3]
    ldr x3, [x2, x1, lsl #3]
    mov sp, x3
    ldp x19, x20, [sp, #0]
    ldp x21, x22, [sp, #16]
    ldp x23, x24, [sp, #32]
    ldp x25, x26, [sp, #48]
    ldp x27, x28, [sp, #64]
    ldp x29, x30, [sp, #80]
    add sp, sp, #96
    ret
.section .bss,"aw",@nobits
.balign 8
kern_sp: .skip 32
