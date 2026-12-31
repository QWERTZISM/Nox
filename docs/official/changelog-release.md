# Changelog and release (draft 0.122.0 notes)

**Draft release notes for 0.122.0, not a release.** The tree
version is `0.122.0`; it is not Stable, not 1.0, and not
published. These notes are **unsigned**, the publish
destination is **github.com/QWERTZISM/Nox**, and the security-reporting
channel is **github.com/QWERTZISM/Nox** (criterion N60, failed) — no URL,
contact, or signing identity is invented here. A public release
must not ship with placeholder security contact or without the
owner decisions listed at the end. The full history is
[CHANGELOG.md](../../CHANGELOG.md) (newest first) and the
RC/dev snapshot notes are [RELEASE-RC.md](../../RELEASE-RC.md);
where older entries state older counts, the item-28 facts on
this page supersede them for the current tree.

## Status at a glance

- Mission criteria: 40 verified / 26 partial / 2 prior pass /
  1 failed (N60 security channel) / 2 insufficient, of 71
  (re-scored item 28-H).
- Standard library: 306 modules (163 `std/`, 94 `std/nx/`,
  21 `std/web/`, 28 `std/nui/`), with a generated API page per
  module. Hello program: 6,120 B.
- Rocq: 983 declarations, 983/983 assumptions closed (item 29 closure); not a
  verified compiler (LLVM and the C seed/bridge remain
  trusted). See [formal verification](formal-verification.md).
- Unsafe audit: 1,567 sites (900/42/625); channel type
  confusion ×6 fixed, checkpoint longjmp ×2 contained/
  labelled (not class-c = 0).
- Definition-cache cross-program reuse: 45/51 units for a
  second program over a sealed standard-library closure.
- Windows compiler kit cross-built and Wine-checked
  (`check`/`ir`; `build` needs `libLLVM.dll`); native Windows
  owed. macOS Mach-O x86_64 + arm64 cross-built and
  unexecuted; native macOS owed. See [targets](targets.md).

## What is in 0.122.0

Language and compiler: top-level programs with no required
`main`; checked arithmetic with explicit `wrapping_*`
intrinsics; lexical ownership with borrow/move and
deterministic cleanup; must-use `Result`; generics, classes,
interfaces, closures with explicit captures, async fibers with
an M:N scheduler and preemption, and auto-derived Send/Sync
checked at spawn/channel/thread boundaries; exact pattern
exhaustiveness for enums/integers (payload enum variants are
not implemented); inferred effects via `nx effects` (nothing
mandatory, unknown/`unsafe`/extern is top); tool-expanded
derive with no syntax change or reflection; FFI with
`unsafe`-gated extern calls and per-target aggregate coercion;
inline assembly, SIMD, and CPU probes with a generic x86-64
default. See the [language reference](language-reference.md).

Tooling: the `nx` project launcher (`init, lock, fmt, lint,
vet, effects, doc, lsp, derive, check, build, test, run`, plus
dispatched `compile`, registry/proxy, `cheader`, `profile`,
`guide|map|show`, and `cover`), incremental check/test verdict
caching and changed-test selection, content-hash compile
caching with definition-level reuse, versioned JSON schemas
for diagnostics/findings/test results/search index, and an LSP
server whose rename is scope-blind. See [tooling](tooling.md).

Targets: native x86-64 Linux (LLVM 19.1.1 primary, 17.0.6
also verified); AArch64/ARMv7/RISC-V64 under qemu; Windows
under Wine; macOS Mach-O cross-built unexecuted; WASM32/WASI
with a six-import host surface; embedded AVR/MSP430/Cortex-M
with emulator evidence and no physical-board claim; a qemu
demo kernel and a QEMU-loaded Linux kernel module; GPU SPIR-V
software-correctness only, with no speed/vendor/CUDA claim; and
a tool-level safety/WCET profile with no certification claim.
See [targets](targets.md).

Formal: Rocq R1–R6, F1 straight-line frontend refinement, and
item-25 A–F expansion to 773 closed declarations and item
28-F to 953 and item-29 closure to 983, with clause
traceability 7 proved-subset / 39 partial / 14 test-only /
9 trusted / 0 open of 69. Item-29 campaigns: fuzz 1,000,000
inputs 0 crash/hang, differential 100,000 programs, reference
model 50,000 evaluated / 2,500 executed exact. See
[formal verification](formal-verification.md).

## Verification labels (no clean gate claimed)

Item 28-B ran the then-158-suite gate on both backends:
158/158 suites on LLVM 19.1.1 (92,757 pass / 0 fail / 9 skip)
and LLVM 17.0.6 (92,789 / 0 / 9), rerun-substituted after
fixes — the Wine failures were a real crt TLS bug plus a
harness TMPDIR abort, both fixed, not environmental. Tranches
C–G then added 5 suites (163 unique total), each run in its
tranche; no single clean 163-suite run is claimed. Skips are
reported as skipped, never counted as PASS. Benchmarks against C are recorded in the
changelog with their measurement conditions; numbers measured
under contention are labelled as such and are not release
claims here.

## Compatibility and support

Only the current 0.x minor is supported, best effort; older
snapshots receive no fixes. The upgrade/recovery window is
drivers from 0.48 onward; IR format is internal with no
stability promise. Minor 0.x bumps may break, with every break
in [MIGRATION.md](../../MIGRATION.md). See
[SUPPORT.md](../../SUPPORT.md) and
[COMPATIBILITY.md](../../COMPATIBILITY.md).

## Owner decisions required before any public/Stable release

1. Publish destination (repository/hosting) — github.com/QWERTZISM/Nox;
   keep local/private until named.
2. Real private security-reporting channel (N60) — owner-to-
   fill; replace the placeholder in [security](security.md)
   and [SECURITY.md](../../SECURITY.md).
3. Signing identity/keys and provenance publication route;
   until then releases are explicitly unsigned with SHA-256
   sidecars.
4. Support owner, support window, advisory process, and
   end-of-support dates.
5. Native Windows build/smoke and native macOS smoke on real
   hardware or CI; public CI runs.
6. Independent consumers and a newcomer study.

Until those exist, the correct label stays RC/dev snapshot,
local only, unsigned, not Stable.
