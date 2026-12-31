# Embedded demo (item 19, workstreams B + D)

No-allocation embedded subset for Nox 0.122.0 and a
demo firmware written in it: GPIO toggle pattern, UART
text/number output, timer tick counter, ISR-increments /
main-loop-observes design. Local only, **emulator-verified,
no physical-board claim**: the firmware runs in simavr
(ATmega328P) and QEMU (`lm3s6965evb`) and produces the
exact host golden UART trace; MSP430 is object/link proof
only. Evidence: `../evidence/item19-D-firmware.md`.

Read `EMBEDDED-SUBSET.md` for the exact subset definition,
panic policy, measured checked-arithmetic cost, subset/
target matrix, sizes vs C, enforcement status and gaps.

Layout: `demo_logic.nx` is target-independent logic with no
imports and no `unsafe`; it calls seven HAL functions
provided by `hal_host.nx` (mock MMIO, traced writes),
`hal_mmio.nx` (invented tiny-MCU profile, object codegen
only), or a datasheet board HAL (`avr/hal_atmega328p.nx`,
`cortexm/hal_lm3s6965.nx`, `msp430/hal_msp430g2553.nx`).
`demo_host.nx` runs the logic on the host under a fixed
simulated-interrupt schedule; `firmware_seq.nx` is the
shared emulator entry (wait/step sequence reproducing the
golden `Nox-EMB ready\ntick=1\ntick=3\ntick=4\n` with the
real timer interrupt); `firmware_avr.nx`,
`firmware_cortexm.nx`, `firmware_msp430.nx` are the board
entries. Trusted non-Nox code is confined to labelled
shims: `avr/shim.c` (avr-libc startup, TIMER1_COMPA
trampoline, abort), `cortexm/startup.S` + `lm3s6965.ld` +
`shim.c` (vector table, SysTick trampoline, semihosting
exit), `msp430/startup.S` + `msp430g2553.ld` (link proof
only). `cmp/` holds equivalent C firmware for the size
comparison; `demo_target.nx` and `demo_isr_x86.nx` are the
earlier object-only / x86_64 interrupt proof forms.

Verify from the `work/` root:

```sh
python3 embedded/host_test.py        # host differential, 52/52
python3 tests/item19_embedded.py     # objects + emulators + C sizes
```

`item19_embedded.py` is 32/32 with the user-local
toolchains at `~/workspace/toolchains/item19-embedded`
present (simavr + QEMU runs, exact golden trace for both
Nox and C firmware, MSP430 link-failure proof); without
them the emulator checks are labelled SKIPs, never passes.
Linked sizes: AVR Nox text/data/bss 3444/450/8 vs C
894/38/8; Cortex-M Nox 2575/160/8 vs C 623/0/8 — causes
measured and labelled in `EMBEDDED-SUBSET.md`.
