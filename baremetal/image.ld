ENTRY(_start)
SECTIONS {
    . = 0x100000;
    .text : { KEEP(*(.text.start)) *(.text .text.*) }
    .rodata : { *(.rodata .rodata.*) }
    . = ALIGN(4096);
    .data : { *(.data .data.*) }
    .bss (NOLOAD) : {
        bss_begin = .;
        *(.bss .bss.*) *(COMMON)
        bss_end = .;
    }
    /DISCARD/ : { *(.eh_frame*) *(.comment) *(.note*) }
}
