# Nox demo kernel (0.77.0-dev)

`projects/nix-kernel/` is a demo kernel for qemu
`qemu-system-aarch64 -machine virt`: pure-Nox policy in
`kernel.nx`, minimal asm glue in `start.S` (entry, exception
vectors, system registers, MMU enable sequence, callee-saved
context switch — only what Nox cannot express).

## What runs

- PL011 UART console (volatile MMIO) with interactive shell:
  `help`, `echo <text>`, `ticks`, `tasks`, `pages`, `exit`
- Identity paging built in Nox: one L1 table, 1GiB blocks
  (device + normal RAM), MMU enabled, UART keeps working
- Physical page allocator (64×4KiB bitmap, alloc/free) and a
  simple bump heap (no free — labelled)
- GICv2 + generic timer: 100Hz IRQ tick through an asm vector
  trampoline into a Nox handler
- Scheduler: 3 tasks (A, shell, B) with real stack switching
  (asm glue), cooperative yield; timer tick is counted in IRQ
  but does not preempt — labelled, not claimed preemptive

Boot proof is in `tests/kernel.py` (in `make test`): builds,
links, boots under qemu, drives the shell over serial, asserts
markers including `Nox-KERNEL-OK`. Missing qemu/clang/ld.lld is
an explicit SKIP, never a pass.

## Language surface used / added

- `mmio_read8/write8`, `mmio_read32/write32`,
  `mmio_read64/write64`: volatile, alignment/null checked,
  `unsafe` only, forbidden in `unsafe scoped` (frontend-only)
- `volatile_load/store` for typed pointers (existing)
- `asm("...")` whitelist extended: aarch64 `wfi`, `dsb sy`,
  `dmb sy`, `isb`; x86-64 `cli`, `sti`, `hlt` (existing:
  `nop`, `pause`, `mfence`, `yield`, `dmb ish`, `fence rw,rw`,
  `asm_u32` register ops). Arbitrary asm text is rejected —
  the whitelist is the safety story; anything else is asm
  glue in a `.S` file linked beside the Nox object.
- `string_addr(s)`: unsafe-only address of a string literal,
  for freestanding printing without hosted `strlen`
- `interrupt function` (existing, x86-64 freestanding) plus
  asm vector trampoline → ordinary Nox handler on aarch64

## Honest limits

Demo kernel, not an OS: qemu only, no real hardware; one arch
(aarch64 virt) for the full demo (x86-64/ARMv7/RISC-V boot
markers remain from earlier tranches); no SMP, filesystem,
network, process isolation, user mode, or driver depth; heap
has no free; paging is identity 1GiB blocks only; scheduler
is cooperative; no framebuffer (serial console only).

## Linux kernel module (item 18, 28 Dec 2026)

`projects/nix-driver/` is a loadable Linux kernel module whose
device policy/state is Nox (`driver.nx`, zero `unsafe`/`extern`)
with thin C glue (`shim.c`: miscdevice, copy_to/from_user, mutex,
/proc, printk, strong `nix_panic_handler` -> `panic`). Built
against Ubuntu 6.8.0-163-generic headers extracted user-locally,
loaded in a QEMU 8.2.2 guest (initramfs + busybox): insmod ->
40 exact userspace checks -> rmmod -> insmod -> 40 checks ->
rmmod, dmesg captured. Suite `tests/item18_driver.py` (SKIP
labelled when kernel/qemu toolchain absent). Unsigned module
taints the guest kernel, labelled; QEMU only, no real-hardware,
PCI/MMIO/DMA/IRQ, Windows, or macOS claim. See
`projects/nix-driver/README.md` and
`evidence/kernel-driver-item18-20261228.md`.
