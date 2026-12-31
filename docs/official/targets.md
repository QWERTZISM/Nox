# Targets and platforms (0.122.0)

A target is claimed only at the level actually run: object,
link, execute, or native. Native Windows and macOS execution are
owed; nothing below upgrades a cross-compile or emulator result
into a native claim. The driver target list is
`x86_64, aarch64, armv7, riscv64, windows, macos, macos-arm64,
wasm32, avr, msp430, cortex-m` (`./nxc-self --targets`); the
evidence matrix is also in [SUPPORT.md](../../SUPPORT.md) and
SEMANTICS S8, and curated limits are in
[platforms and limits](../reference/platforms-limits.md).

## Linux

x86-64 Linux is the verified native host: object, link, execute,
and native, with LLVM 19.1.1 primary and LLVM 17.0.6 also
verified (full-suite attempt with labelled failures; no clean
gate is claimed for either — see
[changelog and release](changelog-release.md)). AArch64, ARMv7,
and RISC-V64 Linux cross-compile and execute under qemu-user,
with freestanding boot markers; they are not native claims.
Host services need the development libraries listed in
[install and build](install-build.md); native x86-64 builds do
not need `clang`/`ld.lld`, cross-compiling and bundled-libc
linking do.

## Windows

`--target windows` is x86_64-pc-windows-gnu (COFF/PE), executed
under Wine. The compiler itself cross-builds with mingw-w64
(MSVC is not claimed): `make windows-driver` produces
`dist-windows/nxc-self.exe` and `nixc.exe` plus Windows runtime
objects, and the kit (exe, `std/` sources and Windows objects,
`libc/`, `nx` launcher with `nx.cmd` shim, `install.ps1`)
installs to `%LOCALAPPDATA%\Programs\Nox`. Verified
under Wine: `--version`, `check`, and `ir` run; `build`/`obj`
additionally need `libLLVM.dll` (LLVM 19.1, 17, or 20.1) beside
`nxc-self.exe` or named by `NIX_LLVM_LIB` — without it the
driver reports exactly that and `--version` still works. No
Windows libLLVM is bundled. **Native Windows execution is owed
a user smoke test.** Labelled limits: TLS/sqlite/compression/
async seam functions return ENOSYS on Windows, tier-2 programs
may need `libwinpthread-1.dll` beside them, and long/Unicode
paths over 260 characters are unsupported.

## macOS

`--target macos` (x86_64) and `--target macos-arm64` produce
Mach-O, cross-built from Linux against bundled headers and
abilists with `clang` + `ld.lld -flavor darwin`, and are
**unexecuted**: native macOS execution, signing, and
notarization are owed a real Mac and are not claimed. The
cross-built binaries are unsigned, so Gatekeeper will
quarantine downloaded copies; on a Mac they still need
`libLLVM.dylib` (19.1, 17, or 20.1) beside the driver or via
`NIX_LLVM_LIB` for `build`/`obj`. A native source build on a Mac
is documented in [install and build](install-build.md) with
instructions verified against the tree, not yet run on a Mac.
Labelled limits: TLS/X.509/EC and lzma/brotli/zstd/argon2 seam
functions return ENOSYS on macOS (sqlite3, zlib, and bz2 use
system libraries), async/fiber runtime functions are ENOSYS
stubs, the definition-level incremental cache is Linux/ELF-only
(`nx compile` falls back to the whole-closure cache plus the
ordinary driver build), and TSan runtime availability under
`--race` is unproven.

## WASM

`--target wasm32` produces one WebAssembly module per program in
WASI preview1 command shape. It needs external `clang` and
`wasm-ld`; the C seed does not accept `wasm32`, and
`--freestanding`, `--libc ...`, and `--race` combined with
`wasm32` are rejected with named errors. `wasm32` is
deliberately not in `nx build --all-targets`, because host-seam
programs cannot link for WASI. The whole host import surface is
six WASI preview1 functions (`fd_write`, `proc_exit`,
`clock_time_get`, `random_get`, `args_sizes_get`, `args_get`);
there are no threads, no filesystem, no sockets, no stdin, no
environment, and no callbacks into a running instance. A panic
prints the same message and exits 101, with
`stack backtrace: unavailable on this target` instead of frames.
Of the 306 standard modules, 108 are available (retained-link
clean), 177 available-partial (the called pure subset links),
17 unavailable-link, 2 unavailable-runtime, and 2
unavailable-build; unsampled modules are not claimed
API-verified. Node WASI and real headless-Chrome execution of
a hello module via the shim (item 28-E, stdout 42) are the
verified levels; demo page rendering is not browser-verified
and Wasmtime is untested on the build host. See [WASM.md](../../WASM.md).

## Embedded

`--target avr`, `--target msp430`, and `--target cortex-m`, plus
`--freestanding` with `--custom-allocator`, cover the
no-allocation embedded subset: fixed-width integers, bounded
loops, checked arithmetic, HAL-boundary `unsafe` only. The demo
firmware runs in two emulators (simavr ATmega328P and QEMU
`lm3s6965evb`) producing the exact host golden UART trace;
MSP430 is object/link proof only. **No physical board has run
any of this**: clock fuses, bootloader, watchdog, and low-power
are unproven. See the subset definition in the tree
(`embedded/EMBEDDED-SUBSET.md`, linked from
[install and build](install-build.md) only as a path, since it
is outside `docs/`).

## Kernel and driver

Freestanding builds target bare metal with volatile MMIO
(`mmio_read32/write32` and friends, `unsafe` only), a whitelisted
inline-assembly surface, `interrupt function`, and a panic hook
as the only reporting path. The demo kernel boots under
`qemu-system-aarch64 -machine virt` (UART shell, identity
paging, page allocator, GICv2 timer, cooperative scheduler) and
is a demo, not an OS: qemu only, no real hardware, no SMP,
filesystem, network, process isolation, or user mode. Separately,
a loadable Linux kernel module whose device policy is Nox (zero
`unsafe`/`extern`) with thin C glue was built against extracted
Ubuntu headers and loaded in a QEMU guest (insmod, 40 exact
userspace checks, rmmod, repeated); the unsigned module taints
the guest kernel, and there is no real-hardware, PCI/MMIO/DMA/
IRQ, Windows, or macOS driver claim. See
[KERNEL.md](../../KERNEL.md).

## GPU SPIR-V

GPU support is software-correctness only: a documented
restricted Nox kernel subset is translated by
`tools/gpu_spirv.py` to SPIR-V 1.3 for the Vulkan 1.1
environment, validated with `spirv-val`, and executed on a
software renderer (Mesa lavapipe) with differentials against a
CPU reference. **No speed, occupancy, transfer, vendor, or CUDA
claim is made**, and software-renderer correctness says nothing
about hardware GPU behaviour. Labelled divergences from CPU
Nox: wrapping overflow, SPIR-V division/remainder semantics,
division by zero is undefined (no trap), no short-circuit
`&&`/`||`, no bounds checks, 1-D dispatch, workgroup-scope
barrier only; no textures, atomics, subgroups, or presentation.
Anything outside the subset is rejected, never silently
miscompiled. See [GPU.md](../../GPU.md).

## Safety / real-time profile

The safety profile is tool-level, with no new syntax:
`tools/safety_profile.py` checks explicit panic sites,
inventories unproven panic sites (indexing, division, checked
arithmetic, unwrap), and rejects allocation constructs,
unbounded loops, and recursion; `tools/wcet.py` gives a
per-function cycle bound from a documented cost model and a
stack bound, or `UNBOUNDED` with located reasons — never a
number it cannot justify. **No certification is claimed** (no
DO-178C/DAL, IEC 61508/SIL, or ISO 26262/ASIL), WCET/stack are
analytical estimates ignoring pipelines, caches, wait states,
interrupts, and optimisation, and the Rocq assurance does not
prove this profile or any demo allocation-free. Imports are not
followed by the checkers. See
[SAFETY-PROFILE.md](../../SAFETY-PROFILE.md).

## Limits that apply everywhere

Guard budgets reject with located diagnostics rather than
exhausting memory (combined source, module count, token and
binding budgets — see [LANGUAGE.md](../../LANGUAGE.md)); these
can reject legitimate large sources and are documented limits,
not silent failures. Input is trusted: the compiler is not
hardened as a sandbox for hostile source. Payload enum variants
are not implemented on any target, and the hello program is
6,120 B on the native Linux build.
