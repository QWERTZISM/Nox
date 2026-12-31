# Formal verification (0.122.0)

Nox has a mechanized Rocq (Coq 8.18.0) development over a
modelled core subset, plus SMT models and differential testing.
The headline numbers, stated with their boundary:

- **983 declarations** (583 theorems + 261 lemmas + 135
  examples + 4 corollaries) across 14 theory files, **983/983 `Print
  Assumptions` closed under the global context**, with 0
  `Admitted`/`Axiom`/`Parameter`/`Hypothesis` hits, enforced by
  scan.
- **This is not a verified compiler.** There is no
  CompCert-style claim: LLVM, the C seed, the C bridge/host
  seam, the frontend outside the proved fragments, the Python
  IR translator, the linker, the allocator, the scheduler
  implementation, and libc/libm/native libraries remain trusted.
  The path from real frontend output to a running binary crosses
  every row of that trusted base.

The assurance gate is one command, `bash formal/rocq/assurance.sh`;
with no `coqc` reachable it prints that the proofs were NOT
checked and exits 3 — absence is never a pass. The full
enumeration is in the tree at `formal/rocq/TRUSTED_BASE.md`,
`formal/rocq/THEOREMS.md`, `formal/rocq/INVENTORY.md`, and
`formal/rocq/TRACEABILITY.md`; [FORMAL.md](../../FORMAL.md)
summarises the earlier SMT tranches.

## Tranches

- **R1 — core semantics.** Checked i32 add/sub/mul/neg/div/rem
  correctness against the integers (overflow, division by zero,
  and `INT_MIN / -1` trap, never wrap), bounds-checked index
  with its elision precondition, determinism, expression
  progress/preservation, `defer` LIFO exactly-once, must-use
  panic, dynamic ownership traps.
- **R2 — soundness.** Statement progress/preservation, static
  no-use-after-move/drop, cleanup exactly once including nested
  blocks and none on panic, multiple must-use obligations in
  typing state, Send/Sync derivation sound and complete for
  modelled types, functions, copy-capture closures, byte-list
  strings, int vectors.
- **R3 — correspondence.** Encoder injectivity theorems and a
  differential of 4,040 generated programs with 0 mismatches
  between model and compiled Nox. Extraction is not used;
  outcomes are by `vm_compute`, cross-checked against kernel
  reduction on a 321-outcome sample (agree 321/321).
- **R4 — translation validation.** A verified checker whose
  acceptance implies identical observable outcomes, a
  model-lowering simulation, bounds-elision correctness under
  its proved precondition with counterexamples outside it, and
  mutant lowerings (wrapping, dropped bounds check, swallowed
  panic, dropped/FIFO cleanup) always rejected and shown to
  change semantics.
- **R5 — concurrency and trusted boundary.** An abstract
  scheduler model (no lost wakeup, join only terminal, cancel
  idempotent, terminal absorbing, progress; fairness partial/
  trusted), Send/Sync spawn/share connection, and a proved
  false-`unsafe impl` lost-update counterexample showing exactly
  what a wrong unsafe impl re-admits. The trusted base is
  enumerated with sizes, evidence, and failure modes.
- **R6 — assurance gate.** Reproducible checking, machine
  inventory of every declaration, and clause traceability
  (below). Negative controls (injected `Admitted`/`Axiom`) are
  caught.
- **F1 — frontend-to-model-IR refinement, straight-line int
  fragment.** A proved recognizer over real frontend IR:
  per-program, 500/500 genuine programs accepted with equal
  outcomes and 1000/1000 textual mutants rejected. Translator,
  LLVM, and the C seed remain trusted, and the fragment is
  straight-line integer code only.
- **Item 25 A–F — formal expansion.** F2 refinement (CFG,
  functions, identity literals, strings/vectors/closures subset
  plus a proved canonical-IR parser; 300 genuine / 600 mutants),
  checker models (exhaustiveness/usefulness/coherence/
  narrowing; differential 1116/1116), cache models (hit/seal/
  canonicalisation under trusted crypto), codegen models
  (bounds/SIMD/asm/HashMap/borrowed-field), target/runtime
  models (WASM/SPIR-V/embedded/ENOSYS correspondence), and
  stdlib/tool models (contracts/effects/transpiler/safety/WCET
  in the model). Model-to-implementation correspondence remains
  partial/trusted per tranche; these 499 declarations plus the
  274 of R1–R6+F1 made the 773 total at item 25.

- **Item 28-F — formal expansion.** Expansion28.v adds 180
  declarations (953 total): generics/classes/closures/FnOnce,
  float IEEE shape (rounding test-only), strings/vectors,
  shifts/casts/enums/layout/literals, precedence grammar
  (round-trip examples only), extern dedup S7.1c, channel-tag /
  checkpoint-owner / TSan-fiber models, checker/codegen/cache/
  target/stdlib contracts, and proved-IR-parser ∘ recognizer
  composition (no trusted translator in that fragment).
  Differential `tests/item28f_formal.py` 105/105.

- **Item 29 — closure.** Closure29.v adds 30 declarations
  (983 total): checkpoint contract (acceptance iff, owner/
  migration/zero rejection, safe jump skips no cleanup,
  may-jump propagation), module-private visibility
  (S6.25 resolution/mangling), and the S0.7 emitted-shape
  model. Traceability is 69 clauses, 0 open: S0.7 partial
  (sampled IR inspection), S6.17/S8.1 test-only scoped
  claims (local OpenSSL differential + fake ACME; verified
  target matrix) with public-CA/live ACME and native
  Windows/macOS execution still owed external evidence.

## Trusted base (summary)

Trusted until proved, with the mitigation path stated in the
tree: the frontend (`bootstrap/*.nx`) outside the F1/F2
fragments; the Python IR translator; the C seed compiler (a
seed bug or backdoor would propagate undetectably by
self-hosting alone — diverse double-compiling is the path); the
C bridge/host seam; LLVM IR-to-object (pinned 19.1/17/20.1,
never silently newer); the linker and libc startup; the `nx`
Python driver; the allocator/arena; the scheduler/concurrency
implementation (the model is state-level only); glibc, libm,
OpenSSL, SQLite, and the compression/argon2 libraries where
used; the Coq kernel and `vm_compute`; the Python test
harnesses; and the correspondence between SEMANTICS.md prose
and the mechanization. Model restrictions are labelled per
theorem: i32/bool/`Result` core, branch/loop joins need equal
output contexts, borrow/move captures and FnMut/FnOnce state
are deferred, strings are byte-lists, move-only elements are
deferred, and generics/classes/floats are not modelled.

## Unsafe/FFI obligations

The unsafe boundary is audited, not proved. Item 28-G
recounted all shipped `std/` + `bootstrap/` `.nx` sites:
**1,567 sites** (900 `unsafe` blocks, 42 `unsafe impl`s, 625
`extern` declarations), family classification carried forward
from item 26 (a1368 / b110 / c8 / d57 of 1,543) with the delta
validated-by-construction. Of the 8 class-c sites, async
channel type confusion (6) is fixed by per-type payload tags
(item 28-F) and checkpoint longjmp (2) is contained by a
per-owner context table with the same-stack setjmp contract
labelled — not class-c = 0, so the criterion stays partial.
Each `extern` declaration asserts the named symbol exists with
the declared signature/ABI and ownership; each `unsafe impl
Send/Sync` asserts race-freedom the compiler cannot check. A
wrong declaration is memory unsafety with no diagnostic, which
is why these sites are enumerated rather than assumed.

## Traceability

All 68 SEMANTICS clauses are mapped clause → theorem(s) → test
evidence, with theorem names validated against the inventory:
**PROVED-SUBSET 7, PARTIAL 37, TEST-ONLY 12, TRUSTED 9,
OPEN 3** (item 28-F; S7.1c extern dedup added). PROVED-SUBSET means the modelled fragment is proved
and the remainder is named in the row; it is not a whole-clause
proof for widths or types outside the subset. The three OPEN
clauses are IR inspection in general, live TLS/ACME external
evidence, and native Windows/macOS evidence. Item 28-F
relabelled clauses to 7/37/12/9/3 of 68 (above).

## What this does not claim

No verified-compiler claim while LLVM and the C seed/bridge
remain trusted; no proof that the frontend emits the model IR
in general; no machine-level constant-time or audited-crypto
claim; no certification claim for the safety profile; and no
claim that a proved subset covers a feature outside it.
Mission criteria overall are 40 verified / 26 partial /
2 prior pass / 1 failed (N60 security channel) / 2
insufficient of 71, at version 0.122.0, not Stable.
