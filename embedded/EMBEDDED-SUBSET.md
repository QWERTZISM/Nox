# Nox embedded subset (item 19, workstream B) — 28 Dec 2026

Exact no-allocation subset for tiny-MCU firmware in Nox
0.122.0, plus a demo firmware written in it. Local only.

**Honest status first.** This is a defined subset, a demo, a
host differential test, freestanding object codegen, and
(workstream D, 28 Dec 2026) the demo firmware **running in
two emulators**: simavr ATmega328P and QEMU `lm3s6965evb`,
producing the exact host golden UART trace with the tick
counter incremented by the real timer interrupt. It is
still **not** a physical-board claim: no hardware has run
any of this, clock fuses/bootloader/watchdog/low-power are
unproven, MSP430 is object/link proof only, and the
register map in `hal_mmio.nx` remains an invented,
labelled profile (the board HALs below use datasheet
addresses). Nothing in this directory changes the
language: syntax is unchanged, safety rules are unchanged,
and where the compiler cannot express something today that
is stated as a gap, not worked around silently.

## Files

| File | Role |
|---|---|
| `demo_logic.nx` | Target-independent firmware logic: GPIO pattern, UART text/numbers, timer-tick observation, ISR body. No imports, no `unsafe`, no allocation. |
| `hal_host.nx` | Host HAL: mock MMIO registers in statics, every write traced. |
| `hal_mmio.nx` | Target HAL: volatile MMIO (`mmio_read32/write32/read8`) for the invented tiny-MCU profile. The only `unsafe` in the demo. |
| `demo_host.nx` | Host entry: fixed simulated-interrupt schedule. |
| `demo_target.nx` | Target entry: `firmware_main()` loop + panic hook. Object-compiled only. |
| `demo_isr_x86.nx` | `interrupt function` proof form (x86_64 freestanding only). |
| `host_test.py` | Differential harness: golden trace, both compilers, target objects, negative checks, subset lint. 52/52 on 28 Dec 2026. |
| `firmware_seq.nx` | Shared emulator entry: wait/step sequence reproducing the host golden exactly (coalescing included) + panic hook. |
| `firmware_avr.nx` + `avr/` | ATmega328P datasheet HAL + trusted C shim (avr-libc startup, TIMER1_COMPA trampoline, abort). Runs in simavr. |
| `firmware_cortexm.nx` + `cortexm/` | LM3S6965 datasheet HAL + trusted startup.S/linker script/shim (vector table, SysTick trampoline, semihosting exit). Runs in QEMU. |
| `firmware_msp430.nx` + `msp430/` | MSP430G2553 HAL + startup/linker script. Object/link proof only; link fails on 3 `__mspabi_*` libcalls, never run. |
| `cmp/` | Equivalent C firmware (avr-gcc -Os / clang -Os), same trace in the same emulators, for size comparison. |

The logic calls exactly seven HAL functions
(`hal_gpio_write`, `hal_uart_putc`, `hal_uart_text`,
`hal_timer_start`, `hal_timer_ack`, `hal_tick_increment`,
`hal_tick_read`). Swapping the HAL import swaps host mock
for MMIO; `demo_logic.nx` is byte-identical in both builds.
The tick counter lives in the HAL so the target HAL can make
the ISR increment / main-loop read atomic inside `unsafe`
while the logic stays in safe code.

## The subset (exact)

A program is in the embedded subset v1 iff every rule below
holds. "Banned" means banned by this definition even where
the compiler would accept the construct; enforcement status
is stated per rule at the end.

### Allowed

- **Types:** fixed-width integers (`int8_t`…`uint64_t`,
  `unsigned char/short/int`), `bool`, `uintptr_t`/`size_t`
  only at the HAL boundary, enums, plain `struct` /
  `packed struct` with scalar/enum/fixed-array fields,
  fixed arrays `T[N]` with literal `N`, and legacy `string`
  **only** as a string literal passed to a HAL text function
  (static storage, NUL-terminated, walked in place — never
  built, indexed, measured or compared in logic code).
  Prefer fixed-width names: `long`, `size_t` and pointers
  are 4 bytes on armv7, 8 elsewhere (SEMANTICS S8).
- **Control flow:** `if`/`else`, `while`, `for i in
  range(lo,hi)`, `switch`/`match` over enums and integers,
  `break`/`continue`/`return`. Every loop bound must be
  evident from the code (constant, fixed array length, or a
  counter that strictly progresses to a bound).
- **Arithmetic:** checked `+ - * / %`, shifts and bitwise
  ops at the operand width; explicit checked casts;
  `wrapping_add/sub/mul/neg/div/rem/shl/shr` only where
  modulo-2^width is the intended semantics (tick counters,
  checksums), each use commented with why wrapping is
  correct there. No implicit conversions exist in Nox at
  all, so widths are always explicit in the source.
- **State:** `static let` scalars and fixed arrays
  (zero-initialised, fixed address, counted in the RAM
  budget); locals including fixed arrays (stack budget by
  inspection — see gaps); `const` scalars.
- **Functions:** plain functions, including generic
  functions instantiated only with subset types (each
  instantiation counts against the code-size budget).
  `defer` only with a subset body, never in an ISR, and
  never as a correctness mechanism across a panic (panic
  does not unwind, so defers do not run).
- **Errors:** status returns (enum or integer code) checked
  by the caller, or panic for programming errors that must
  never happen. See Result below.
- **Hardware access:** only inside a HAL file, only via
  `mmio_read8/32/64`, `mmio_write8/32/64`,
  `volatile_load/store`, `atomic_*` on statics, `string_addr`
  on literals, and the whitelisted `asm("...")` barriers —
  all inside `unsafe`, following `projects/nix-kernel` and
  `examples/mini_mmio.nx` (SEMANTICS S5.4). `extern function`
  only for startup/board glue declared in the HAL.
- **Interrupts:** an ordinary handler function called from
  an asm vector trampoline (kernel pattern), or
  `interrupt function` on freestanding x86_64. ISR body
  rules below.

### Banned

- **Heap allocation, in every spelling:** `alloc(n)`,
  `Vector<T>` / `HashMap<K,V>` / list and dict literals,
  owned `String` and all growth (`push`, `append`,
  `append_byte`, …), `concat`/`substr` and the legacy
  string arena, f-strings with fields (dynamic text arena;
  `--freestanding` rejects them), `TempArena`, `Arc`/`Rc`/
  `Mutex` handles, async fibers, threads, channels. If it
  needs an allocator — hosted or `--custom-allocator` — it
  is out. The subset needs no allocator at all.
- **Std imports.** No `import "std/..."` in subset v1.
  (Also a practical fact, verified 28 Dec: imports are
  confined to the entry file's directory tree, so
  `std/outcome.nx` is not even importable from an entry in
  `embedded/`; a package layout would be needed.) The demo
  imports only its sibling HAL/logic files.
- **`Result<T,E>` / `Option<T>`:** not in v1. Their
  combinators take closures, and a named (erased) closure
  value has one heap environment allocation — banned above.
  Plain `ok`/`err`/`is_ok`/`unwrap` on scalar payloads was
  **not** measured freestanding in this workstream (std is
  not importable from here, see above), so it is excluded
  rather than assumed allocation-free. Must-use Result
  (S6.24) remains the hosted rule; embedded v1 uses status
  returns, which the compiler does **not** force the caller
  to check — a real, labelled weakening versus Result, and
  the first thing to revisit if scalar Result is proven
  allocation-free freestanding.
- **Closures, all forms.** Inferred-environment closures are
  documented as inline/no-heap, but v1 bans them anyway for
  audit simplicity; named erased closures allocate and are
  banned absolutely. No callback registration in v1.
- **Classes, interfaces, virtual dispatch, destructors.**
  Plain structs only. (Scalar classes might be
  allocation-free in some shapes; v1 does not rely on
  proving that per class.)
- **`float` / `double`.** IEEE float never panics, but on a
  tiny MCU it means soft-float library code or FPU state
  that ISR entry/exit must save, and neither is budgeted
  here. Use fixed-point integer arithmetic. The compiler
  does not ban float under `--freestanding`; this is a
  subset rule.
- **Recursion, direct or mutual.** There is no stack-depth
  analysis or bound in the toolchain today, so no recursive
  call graph is admitted, even though plain integer
  self-recursion in accumulator form compiles to a loop.
  The demo kernel's recursive `print_u64` is deliberately
  not copied; `demo_uart_u32` is iterative with a fixed
  10-digit buffer. (Verified: mutual recursion in
  `examples/mini_types.nx` compiles fine hosted — the ban
  is the subset's, not the compiler's.)
- **Hosted facilities:** `print`, `len(string)`, string
  indexing, file/console/network std. `--freestanding`
  already rejects `print`, `len`, string indexing and
  f-strings (asserted in `host_test.py`).
- **`unsafe` outside the HAL**, raw pointers in logic code,
  pointer/integer casts in logic code, arbitrary inline asm
  (the whitelist and linked `.S` glue are the only asm).
- **Blocking or unbounded work in an ISR** (below), and
  division/modulo in an ISR or hot path without a size/time
  budget: on the armv7 object the UART number formatter
  (the only division in the demo) is the largest function
  at 680 bytes of the 2,240-byte text (see sizes).

### ISR rules

An interrupt handler in the subset may only: acknowledge
the peripheral, update atomic/static state with
non-panicking operations, and return. Concretely: no UART
polling or any blocking wait, no allocation, no float, no
division, no locks, no `panic`/`assert`/`unreachable`
statements (compile-time rejected inside `interrupt
function`; a checked-operation panic inside any handler
still goes to the panic hook and never returns, S0.4), and
no checked arithmetic that can overflow — the tick
increment is `atomic_fetch_add`, which wraps at 2^32
instead of trapping. Shared ISR/main state is atomic
(`atomic_fetch_add` relaxed in the ISR, `atomic_load`
acquire in the main loop, the `examples/mini_interrupt.nx`
pattern) or single-writer/single-reader by construction
and documented as such. Volatile MMIO is not a memory
fence (S5.4); ordering barriers are whitelist `asm` or
startup glue.

## Panic behaviour on an MCU

Hosted, a panic prints reason + location and exits 101,
with no unwinding (destructors, defers and `atexit` do not
run). Freestanding, the panic hook
`nix_panic_handler(reason,file,line,col,func,msg)` is the
only reporting path: the runtime calls it and traps (halts)
if it returns; the emitted weak default does nothing, so
with no hook a panic is a bare trap with no console output.
A panic inside the hook traps immediately.

Subset policy, implemented in `demo_target.nx`: define the
hook, report the reason on the UART, then halt forever.
Never return to the state that panicked, never attempt
recovery in-process. Whether a watchdog then resets the
board is board policy, not provided here. Only `reason` is
printed in the demo because `msg` may be null and walking
a null string would trap inside the hook; the demo kernel
guards `msg` with a `string_addr` null check, and a board
port that wants file/line/msg should do the same.

Design consequence: every checked operation is a potential
halt. That is the safety story (overflow, division by
zero, bad shift, out-of-range cast/index trap instead of
corrupting memory), and it means subset code must make
panic paths unreachable by construction on inputs the
hardware can actually produce — bounds evident, divisors
non-zero, counters wrapping by design.

## Checked-arithmetic cost (measured, labelled)

Probe (compile-verified 28 Dec 2026, freestanding objects,
`nxc-self obj --freestanding --target <t> -O2`):

```Nox
function add_checked(a:int,b:int):int { return a+b; }
function mul_checked(a:int,b:int):int { return a*b; }
function add_wrap(a:int,b:int):int { return wrapping_add(a,b); }
function mul_wrap(a:int,b:int):int { return wrapping_mul(a,b); }
function inc_checked(a:uint32_t):uint32_t { return a+1; }
function inc_wrap(a:uint32_t):uint32_t {
    return wrapping_add(a,(uint32_t)1);
}
```

Function sizes in bytes (`nm -S`):

| Function | x86_64 -O2 | armv7 -O2 |
|---|---|---|
| `add_checked` | 22 | 28 |
| `add_wrap` | 4 | 8 |
| `mul_checked` | 23 | 32 |
| `mul_wrap` | 6 | 8 |
| `inc_checked` (u32) | 22 | 28 |
| `inc_wrap` (u32) | 4 | 8 |
| shared `nix.panic` stub | 33 | 48 |
| per panic site metadata | — | 32 each (3 sites) |

So at -O2 a checked 32-bit add/multiply costs roughly
18–24 bytes more than the wrapping form on these targets,
plus 32 bytes of panic-site metadata per site on armv7,
plus one shared panic stub per program. The non-panic path
carries no added stores: each checked op is the operation
plus a conditional branch to a cold panic block (S0.7),
branch-weighted 1:1000 in the IR. No cycle counts are
claimed: nothing was run on hardware, and the host numbers
would not transfer. Budget rule: checked arithmetic is the
default everywhere; `wrapping_*` is for counters/checksums
where wrap is the semantics, not a size optimisation to
sprinkle — each use is a place overflow stops being caught.

Same probe on the tiny targets (workstream D, `-O2`,
function sizes in bytes): checked i32 add 58 (avr) / 20
(cortex-m) / 42 (msp430) vs wrapping 10/4/14; checked i32
mul 88/28/56 (msp430 plus a `__mulosi4` libcall) vs
wrapping 28/4/22; shared `nix.panic` stub 142/32/106.
Full table in `evidence/item19-D-firmware.md`.

## Demo firmware

`demo_init()` starts the timer (period 1000), drives LED
pin 5 low, prints `Nox-EMB ready` on the UART.
`demo_timer_isr()` increments the tick and acknowledges.
`demo_step()` (main loop) observes the tick: on a new tick
it writes the GPIO pattern `1,0,1,1` indexed by tick count
and reports `tick=<n>` on the UART; ticks arriving faster
than the loop coalesce to the latest count. Number output
is iterative decimal over a fixed buffer.

Host differential (`host_test.py`, 52/52): the same logic
on the mock HAL under a fixed simulated-interrupt schedule
produces the exact golden write sequence (55 trace lines:
timer start, 4 GPIO writes, 35 UART bytes reconstructing
`Nox-EMB ready\ntick=1\ntick=3\ntick=4\n`, 4 ISR ticks and
acks, final mock registers `gpio_out 32, gpio_writes 4,
uart_bytes 35, timer_period 1000, timer_running 1,
timer_acks 4, ticks 4`), byte-identical under the frontend
(`nxc-self build --audit-heap -O2`, zero live heap blocks)
and under the C seed (`./nixc build`). The logic + host HAL
are in the seed subset; the MMIO HAL and `interrupt
function` are frontend-only and the seed rejecting them is
asserted, not hidden.

Target objects (`nxc-self obj --freestanding -O2`,
`demo_target.nx` = logic + MMIO HAL + panic hook, zero
undefined symbols on every target):

| Target | text | data | bss |
|---|---|---|---|
| armv7 | 2,240 | 128 | 8 |
| aarch64 | 1,944 | 184 | 8 |
| x86_64 | 1,382 | 280 | 8 |
| riscv64 | 1,374 | 280 | 8 |

These are unlinked object sizes with every function
exported (`nx_*`), panic runtime and site metadata
included — not a linked, garbage-collected firmware image
size, and not a claim that this fits any particular MCU.
BSS is the two tick/last-seen words. The x86_64 interrupt
proof object is 17 bytes text / 4 bytes bss.

### Emulator runs (workstream D)

The same `demo_logic.nx`, with datasheet HALs and the
wait/step entry in `firmware_seq.nx` (step at tick 1,
wait through 2, step at 3, step at 4 — the host schedule's
coalescing, driven by the real timer interrupt), runs in
simavr (ATmega328P, Timer1 CTC 40 ms tick, UART 9600) and
QEMU `lm3s6965evb` (SysTick, UART0), both producing
exactly `Nox-EMB ready\ntick=1\ntick=3\ntick=4\n`;
QEMU exits 0 via semihosting, simavr ends by timeout in
the halt loop. Trusted non-Nox code is confined to
labelled shims: avr-libc startup + ISR trampoline +
`abort` (AVR), vector table/startup/linker script +
SysTick trampoline (Cortex-M). MSP430 compiles and its
link fails on exactly `__mspabi_slll/divul/mpyl`; no run
is claimed. Harness: `tests/item19_embedded.py`, 32/32
with toolchains present, labelled skips without.

Linked firmware sizes vs equivalent C (`embedded/cmp/`,
same trace asserted in the same emulators):

| firmware | text | data | bss | flash | RAM |
|---|---:|---:|---:|---:|---:|
| AVR Nox | 3,444 | 450 | 8 | 3,894 | 458 |
| AVR C (-Os) | 894 | 38 | 8 | 932 | 46 |
| Cortex-M Nox | 2,575 | 160 | 8 | 2,735 | 168 |
| Cortex-M C (-Os) | 623 | 0 | 8 | 623 | 8 |

Nox is ~4.2–4.4× the C flash for this demo. Measured
causes: checked arithmetic + panic-site metadata (bulk of
`data`), 32-bit logic on 8/16-bit parts (u32 formatter
508 B AVR / 844 B Cortex-M), and no per-function sections
(one exported `.text`; `--gc-sections` cannot reclaim
inlined duplicates). There is no `-Os` driver option and
AVR `-O0` fails to emit (LLVM branch-range error).

Subset/target matrix (28 Dec 2026):

| target | logic | HAL | startup/vector | run |
|---|---|---|---|---|
| host x86_64 | golden 52/52 | mock | hosted | yes |
| armv7/aarch64/riscv64 | object | invented profile | none | no |
| avr (ATmega328P) | object+link | datasheet | avr-libc + shim | simavr |
| cortex-m (LM3S6965) | object+link | datasheet | startup.S + .ld | QEMU |
| msp430 (G2553) | object | datasheet | script only | no (libcalls) |

## Enforcement today, and gaps

Enforced by the compiler now: `--freestanding` rejects
`print`, `len(string)`, string indexing and f-strings;
`panic`/`assert`/`unreachable` statements are rejected in
`interrupt function`; MMIO/atomics are `unsafe`-only and
frontend-only; ownership/must-use rules apply as hosted.
Enforced by `host_test.py`: golden sequence, heap audit,
zero undefined symbols, and a textual lint that
`demo_logic.nx` contains no banned tokens.

**Not enforced / not expressible today (gaps):**

1. **No `--embedded` subset flag.** Nothing stops subset
   code from importing a collection type or using float or
   recursion under `--freestanding` (with a custom
   allocator, heap types can compile freestanding). The
   subset is a definition + lint + review today, not a
   compiler-checked profile. A checker pass over the banned
   list is the obvious next step and is not done here.
2. **`interrupt function` is x86_64-freestanding only**
   (verified: armv7 rejects it with "interrupt requires
   freestanding x86_64"). ARM/RISC-V MCU handlers are
   ordinary functions behind an asm vector trampoline,
   which the board port must supply; interrupt entry/exit
   register saving is therefore not compiler-proven here.
3. **No volatile-typed static.** Shared ISR/main state must
   go through `atomic_*` (or `volatile_load/store` on a
   pointer) inside `unsafe` in the HAL; a plain static read
   in a polling loop has no volatile guarantee. The demo
   design keeps the counter in the HAL for exactly this
   reason.
4. **No stack-usage analysis.** Fixed arrays are bounded,
   recursion is banned, but worst-case stack depth is by
   inspection only; no tool output budgets it.
5. **Scalar `Result`/`Option` allocation freestanding is
   unmeasured** (std not importable from this directory),
   so status returns are used and caller-checking is
   convention, not compiler-enforced.
6. **Board support is emulator-scoped.** Workstream D
   added datasheet HALs, startup/vector/linker pieces and
   emulator runs for ATmega328P and LM3S6965, but clock
   fuses/tree, bootloader, watchdog, low-power and DMA are
   still unproven, MSP430 has no libcall provider or
   emulator, and no physical hardware has run anything.
   The invented `hal_mmio.nx` profile also silently
   panic-folds on 16-bit-pointer targets (addresses
   truncate to null; no located diagnostic — bug filed in
   the workstream-D evidence).
7. **Timing is emulator-only.** Printing finishing within
   one 40 ms tick is proven in simavr/QEMU at the stated
   settings; interrupt latency, jitter and baud behaviour
   on hardware are unmeasured.

## What a physical board port would still add (not done)

The emulator port (datasheet HALs, startup, vector
trampolines, linker scripts, UART trace vs host golden)
is done for ATmega328P/simavr and LM3S6965/QEMU. A
physical port still needs: clock fuse/tree verification,
bootloader/flashing path, watchdog and low-power policy,
stack/RAM budget measurement, interrupt-latency and baud
measurement on hardware, and a soak run. Until then:
logic proven on host, firmware proven in two emulators,
hardware unproven.
