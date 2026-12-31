ENTRY(_start)
SECTIONS {
  . = 0x40000000;
  .text : { KEEP(*(.text.start)) *(.text .text.*) }
  .rodata : { *(.rodata .rodata.*) }
  .data : { *(.data .data.*) }
  .bss (NOLOAD) : { bss_begin = .; *(.bss .bss.*) *(COMMON) bss_end = .; }
  /DISCARD/ : { *(.eh_frame*) *(.comment) *(.note*) }
}
