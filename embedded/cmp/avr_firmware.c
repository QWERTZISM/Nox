/* SPDX-License-Identifier: MIT
 * Item 19 workstream D: C comparison firmware, ATmega328P.
 * Same registers, same 40 ms Timer1 CTC tick, same wait
 * sequence and UART output as the Nox firmware
 * (embedded/firmware_avr.nx), written the ordinary avr-gcc
 * -Os way. Differences that remain are labelled in
 * evidence/item19-D-firmware.md: C arithmetic is unchecked
 * (no panic sites/metadata), C functions are static and
 * garbage-collected per-function, and the tick is a plain
 * volatile uint32_t read without the double-read guard. */
#include <avr/io.h>
#include <avr/interrupt.h>
#include <stdint.h>

static volatile uint32_t ticks;
static uint32_t last_seen;

static void uart_putc(char c)
{
    while (!(UCSR0A & (1 << UDRE0))) {
    }
    UDR0 = (uint8_t)c;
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
    uint8_t bit = (uint8_t)(1u << pin);
    DDRB |= bit;
    if (value) {
        PORTB |= bit;
    } else {
        PORTB &= (uint8_t)~bit;
    }
}

static uint32_t pattern(uint32_t tick)
{
    static const uint32_t p[4] = {1, 0, 1, 1};
    return p[tick % 4];
}

ISR(TIMER1_COMPA_vect)
{
    ticks++;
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

int main(void)
{
    UBRR0H = 0;
    UBRR0L = 103;
    UCSR0C = 6;
    UCSR0B = (1 << TXEN0);
    DDRB |= (1 << PB5);
    sei();

    last_seen = 0;
    OCR1A = 9999;
    TCNT1 = 0;
    TCCR1A = 0;
    TCCR1B = (1 << WGM12) | (1 << CS11) | (1 << CS10);
    TIMSK1 |= (1 << OCIE1A);
    gpio_write(5, 0);
    uart_text("Nox-EMB ready\n");

    wait_tick(1);
    step();
    wait_tick(3);
    step();
    wait_tick(4);
    step();
    for (;;) {
    }
    return 0;
}
