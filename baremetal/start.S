/* Enter with interrupts disabled, 64-bit long mode, flat writable RAM,
   and identity mapping for the linked image. No boot protocol implied. */
.section .text.start,"ax"
.global _start
.type _start,@function
_start:
    cli
    cld
    lea stack_top(%rip), %rsp
    lea bss_begin(%rip), %rdi
    lea bss_end(%rip), %rcx
    sub %rdi, %rcx
    xor %eax, %eax
    rep stosb
    call nx_kernel
    mov %eax, boot_result(%rip)
1:  hlt
    jmp 1b
.section .bss,"aw",@nobits
.global boot_result
.balign 4
boot_result: .skip 4
.balign 16
.skip 16384
stack_top:
.section .note.GNU-stack,"",@progbits
