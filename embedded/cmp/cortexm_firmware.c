/* SPDX-License-Identifier: MIT
 * Item 19 workstream D: C comparison firmware, LM3S6965.
 * Same registers, SysTick period, wait sequence and UART
 * output as the Nox firmware (embedded/firmware_cortexm.nx),
 * clang -Os, linked with the identical trusted startup
 * (cortexm/startup.S + lm3s6965.ld + shim.c). Entry symbols
 * use the nx_ names so the shared startup links unchanged.
 * Labelled differences: unchecked C arithmetic (no panic
 * sites/metadata), static per-function GC, plain volatile
 * tick instead of atomic increment/load. */
#include <stdint.h>

#define REG32(a) (*(volatile uint32_t *)(a))

static volatile uint32_t ticks;
static uint32_t last_seen;

static void uart_putc(char c)
{
    while (REG32(0x4000C018) & 32u) {
    }
    REG32(0x4000C000) = (uint32_t)(uint8_t)c;
}

static void uart_text(const char *s)
{
    while (*s) {
        uart_putc(*s++);
    }
}

static void uart_u32(uint32_t v)
{
    char digits[10];
    int count = 0;
    if (v == 0) {
        uart_putc('0');
        return;
    }
    while (v > 0) {
        digits[count++] = (char)('0' + (v % 10));
        v /= 10;
    }
    while (count > 0) {
        uart_putc(digits[--count]);
    }
}

static void gpio_write(uint32_t pin, uint32_t value)
{
    uint32_t bit = 1u << pin;
    REG32(0x40025000 + (bit << 2)) = value ? bit : 0;
}

static uint32_t pattern(uint32_t tick)
{
    static const uint32_t p[4] = {1, 0, 1, 1};
    return p[tick % 4];
}

void nx_demo_timer_isr(void)
{
    ticks++;
    (void)REG32(0xE000E010);
}

static void step(void)
{
    uint32_t now = ticks;
    if (now == last_seen) {
        return;
    }
    last_seen = now;
    gpio_write(5, pattern(now));
    uart_text("tick=");
    uart_u32(now);
    uart_text("\n");
}

static void wait_tick(uint32_t target)
{
    while (ticks < target) {
    }
}

void nx_firmware_main(void)
{
    REG32(0x400FE104) |= 1u;
    REG32(0x400FE108) |= 32u;
    for (volatile uint32_t spin = 0; spin < 100; spin++) {
    }
    REG32(0x40025400) |= 32u;
    REG32(0x4002551C) |= 32u;
    REG32(0x4000C030) = 0;
    REG32(0x4000C024) = 27;
    REG32(0x4000C028) = 8;
    REG32(0x4000C02C) = 112;
    REG32(0x4000C030) = 769;

    last_seen = 0;
    REG32(0xE000E014) = 1000u * 2000u - 1u;
    REG32(0xE000E018) = 0;
    REG32(0xE000E010) = 7;
    gpio_write(5, 0);
    uart_text("Nox-EMB ready\n");

    wait_tick(1);
    step();
    wait_tick(3);
    step();
    wait_tick(4);
    step();
}
