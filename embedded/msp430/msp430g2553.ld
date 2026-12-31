/* SPDX-License-Identifier: MIT
 * MSP430G2553: 16K flash 0xC000-0xFFFF, 512B RAM
 * 0x0200-0x03FF, vectors 0xFFE0-0xFFFF. Link proof only
 * (see startup.S); .data copy/.bss zero are NOT provided
 * here, which is one more reason this is not runnable
 * firmware even if the libcalls existed. */
MEMORY
{
    FLASH (rx)  : ORIGIN = 0xC000, LENGTH = 16K - 32
    VECTORS (r) : ORIGIN = 0xFFE0, LENGTH = 32
    RAM   (rwx) : ORIGIN = 0x0200, LENGTH = 512
}

ENTRY(_start)

SECTIONS
{
    .text :
    {
        *(.text*)
        *(.rodata*)
    } > FLASH

    .data :
    {
        *(.data*)
    } > RAM AT > FLASH

    .bss :
    {
        *(.bss*)
        *(COMMON)
    } > RAM

    .vectors :
    {
        KEEP(*(.vectors))
    } > VECTORS
}
