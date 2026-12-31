<!-- SPDX-License-Identifier: MIT -->
# Nox technical documentation

Architecture and internals of Nox 0.122.0 for contributors and AI
agents. User-facing language documentation is in
[../official/language-reference.md](../official/language-reference.md);
normative semantics in [../../SEMANTICS.md](../../SEMANTICS.md);
evidence in [../verification/REPORT.md](../verification/REPORT.md).

## Compiler pipeline

```
.nx source
  -> lexer/parser            bootstrap/lexer.nx, parser.nx
  -> frontend layers         bootstrap/frontend*.nx
       binding/CFG, types, records, ownership, expressions,
       statements, program, closures, print lowering
  -> checker                 exhaustiveness/usefulness with witnesses,
                             coherence, refinement narrowing,
                             Send/Sync derivation, must-use Result
  -> LLVM IR emission        checked arithmetic/bounds guards,
                             proof-bounded elision only
  -> LLVM backend            19.1.1 / 17.0.6 gated, 20.1 fallback
  -> native object/binary    small binaries; hello exactly 6,120 B
```

- **Frontend** is written in Nox (`bootstrap/`), layered so each file
  stays under the 1,200-line cap with acyclic interfaces checked by
  `tests/modules.py`. The driver is `nxc-self`; `nx` is the Python
  project launcher (fmt/lint/lsp/derive/effects/doc/test).
- **C seed** (`src/nix.c`, `src/backend.c`, C17) bootstraps the first
  stage and covers a documented subset (SEMANTICS S9 lists seed
  divergences). Self-hosting is byte-identical: stage-2 and stage-3
  compiler objects match (`make selfhost-check`, both LLVMs).
- **Bridge** (`bootstrap/bridge.c`) links driver, host seams and
  libLLVM (dlopened; `NIX_LLVM_LIB` override). libLLVM is external,
  not bundled — the main deployment caveat on Windows/macOS.
- **Incremental compilation**: content-addressed, HMAC-sealed
  query/verdict and per-define object caches; a hit requires
  byte-identical unit IR plus triple/opt/backend fingerprint.
  Corrupt or forged entries are rejected and rebuilt.
- **Codegen rules**: generic x86-64/SSE2 default (no AVX2 floor);
  wider SIMD only via runtime CPU/OS detection or opt-in. Bounds
  elision only under proved obligations; otherwise the guard stays.
  Checked arithmetic traps; wrapping only on explicit request.

## Runtime

Deterministic cleanup (destructors + `defer`, LIFO, exactly once;
not on panic), panic exit 101 with source location and backtrace,
no GC, no mandatory object runtime. Host services sit behind narrow
C seams (`std/host.c`, `std/nx_host.c`, `std/threads.c`): sockets,
TLS via OpenSSL on Linux (CommonCrypto/BCrypt seams elsewhere),
SQLite, compression, async stackful tasks with a scheduler whose
TSan fiber switching is handled explicitly. Every `unsafe`/`extern`
site is inventoried (1,567 sites) and audited; see the verification
report. ENOSYS seams return -38 with no partial effect where a
platform capability is absent, labelled per target.

## Standard library

306 modules: `std/` core (163), `std/nx/` Python-named (94),
`std/web/` web stack (21), `std/nui/` Nui UI (28, ~210 component
kinds, pure Nox, software-rendered). Generated API reference:
[../reference/](../reference/index.md), regenerate with
`python3 tools/gen_reference.py` after changing any `std/` module.
Public import paths and APIs are stable within the release line:
no rename without a compatibility alias.

## Tooling

`nx` subcommands: init, lock, fmt (idempotent, token-preserving),
lint, vet, effects (inferred, unknown = top), doc, lsp (hover,
definition, completion, rename, diagnostics; rename is scope-blind
and cross-file is absent — labelled limits), derive (comment to
checked-in code), check, build, test, run. Diagnostics carry
byte/char columns and machine-readable JSON. DWARF debug info is
function+line granularity; column is hardcoded 1 (labelled).

## Targets and evidence levels

Linux native verified; Windows compiler cross-built, Wine-verified
for check/ir, native execution owed and build needs user-supplied
`libLLVM.dll`; macOS Mach-O x86_64+arm64 cross-built unsigned and
unexecuted, native owed; WASM32/WASI with hello verified in headless
Chrome; embedded AVR/MSP430/Cortex-M emulator-verified, sizes worse
than C and labelled; kernel driver QEMU-verified; GPU SPIR-V
software correctness on lavapipe, no vendor performance claim.
Detail: [../official/targets.md](../official/targets.md).

## Formal verification architecture

Rocq (Coq 8.18) development in `formal/rocq/`: core semantics,
soundness, correspondence, translation validation, concurrency,
real-IR refinement, checker, caches, codegen, targets, stdlib/tools
theories — **983/983 declarations closed**, 0 admitted, 0 axioms,
traceability 69 clauses with 0 open. This is verified models plus
subset refinement/translation validation, **not a verified
compiler**: LLVM, C seed/bridge, runtime and frontend outside the
proved fragments are trusted and enumerated in
[../../formal/rocq/TRUSTED_BASE.md](../../formal/rocq/TRUSTED_BASE.md).

## Where to change what

Language semantics: `SEMANTICS.md` first, then frontend + seed +
tests in both. New stdlib module: `std/`, API reference regen,
module audit row, smoke test. New target seam: ENOSYS contract,
evidence label, targets doc. Every change: regression test first,
affected suites, structure/docs gates, exact counts in the report.
Rules: [../../CONTRIBUTING.md](../../CONTRIBUTING.md). AI agents:
[../ai/README.md](../ai/README.md) and [../../AGENTS.md](../../AGENTS.md).
