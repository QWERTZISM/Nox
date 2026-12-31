# R1-R6 final report (assurance gate, R6)

Status: **R1-R6 complete, checked** (27-28 Dec 2026) with
pinned Coq 8.18.0 extracted locally (PROVISIONING.md).
Local only, version 0.122.0 unchanged, RC/dev snapshot,
**not Stable, no verified-compiler claim**: LLVM, the C
seed/bridge, the host seam and the frontend-to-model-IR
refinement remain trusted (TRUSTED_BASE.md). Mission criteria
unchanged by R6: 39 verified / 27 partial / 2 prior pass /
1 failed (N60) / 2 insufficient of 71. Owner decisions
unchanged, priority order: N60 security-reporting channel
(blocks public release), signing identity, support
owner/window + public repo/CI, native Windows/macOS,
independent consumers/newcomer study/quiet-host rerun.

## Final totals

- 5 theory files, 3,926 lines: Core.v 766, Soundness.v 1565,
  Correspondence.v 235, TranslationValidation.v 1048,
  Concurrency.v 312.
- **86 theorems + 29 lemmas + 59 examples = 174 declarations,
  174/174 `Print Assumptions` "Closed under the global
  context"** (machine-generated INVENTORY.md/inventory.json;
  every declaration checked, not only the 37 headlines).
- Admitted/Axiom/Parameter/Hypothesis hits: **0**, enforced
  by scan in check.sh + inventory.py. Negative control:
  `Proof. Admitted.` and an `Axiom` injected into a scratch
  copy are both caught (check.sh exit 1; inventory 174/175
  closed, exit 1). The scan was strengthened in R6 after the
  control showed a line-anchored regex missed inline
  `Proof. Admitted.`; the assumptions check caught it anyway.

## What is proved (modelled subset, CORE_SUBSET.md)

- R1 core semantics: checked i32 add/sub/mul/neg/div/rem
  correctness vs Z (overflow/div-zero/INT_MIN/-1 trap, never
  wrap), bounds-checked index + elision precondition,
  determinism, expression progress/preservation, defer LIFO
  exactly-once, must-use panic, dynamic ownership traps.
- R2 soundness: statement progress/preservation through
  exec, static no-use-after-move/drop, cleanup exactly once
  incl. nested blocks and none on panic, multiple must-use
  obligations in typing state, Send/Sync derivation sound
  and complete for modelled types, functions/closures
  (copy captures)/byte-list strings/int vectors.
- R3 correspondence: encoder injectivity theorems;
  differential 4,040 generated programs/verdicts, 0
  mismatches model vs compiled Nox; one model bug found and
  fixed (RwLock Sync). Extraction not used; model outcomes
  by vm_compute (cross-checked in R6, below).
- R4 translation validation: verified checker
  (check_prog_sound: acceptance implies identical observable
  outcomes), model-lowering simulation, bounds-elision
  correctness under proved precondition + counterexamples,
  mutant lowerings (wrapping, dropped bounds check,
  swallowed panic, dropped/FIFO cleanup) always rejected
  and shown to change semantics. Harness: 1,000 expr + 500
  stmt lowerings accepted, 1,932/1,932 model mutants
  rejected, real-IR shape correspondence 200 programs /
  1,203 trapping sites, 544/544 textual IR mutants rejected.
- R5 concurrency/trusted boundary: abstract scheduler (no
  lost wakeup, join only terminal, cancel idempotent,
  terminal absorbing, progress; fairness partial/trusted),
  Send/Sync spawn/share connection, proved false-unsafe-impl
  lost-update counterexample. TRUSTED_BASE.md is the complete
  measured enumeration; unsafe inventory 696 blocks, 35
  unsafe impls, 552 extern decls, per-API audit not done.
- R6 assurance: this report + reproducible gate (below).

## Traceability (TRACEABILITY.md)

All 69 SEMANTICS clauses mapped clause -> theorem(s) ->
test evidence (CLAUSE_MAP.md), theorem names validated
against the inventory (item 29): **PROVED-SUBSET 7**
(S3.1, S3.2, S3.3, S6.3, S6.5, S6.12, S6.24),
**PARTIAL 39**, **TEST-ONLY 14**, **TRUSTED 9**,
**OPEN 0**. S0.7 is partial (sampled IR inspection);
S6.17/S8.1 are scoped test-only claims with public-CA/
live ACME and native Windows/macOS execution still owed
external evidence.
PROVED-SUBSET means the modelled fragment is proved and the
remainder is named in the row; it is not a whole-clause
proof for widths/types outside the subset.

## Reproducibility evidence (R6)

- One command: `bash formal/rocq/assurance.sh` runs
  check.sh (28s), inventory.py (46s), traceability.py (<1s),
  vm_crosscheck.py (7s); total ~81s in the work tree.
- Two-path: the formal/ tree copied to two different paths
  (/tmp/r6-a, /tmp/r6-b/deeper/path), proof caches removed,
  assurance gate ALL PASS in both (79s, 71s; load-labelled,
  parallel work on the machine). Generated INVENTORY.md,
  inventory.json, TRACEABILITY.md byte-identical across
  both paths and the work tree (SHA-256 e00c0e73...,
  d527da52..., 1142fe85...); gate summaries identical.
  Logs: evidence/rocq-r6/r6-a.log, r6-b.log (mission tree).
- Failure mode: with no coqc reachable (empty HOME, system
  PATH), check.sh prints "coqc not found -- Rocq proofs NOT
  checked" and exits 3. Absence is never a pass.
- vm_compute cross-check: 321 sample outcomes (checked
  arithmetic grid incl. boundaries, eval, exec
  trace/cleanup/panic, sendb/syncb, scheduler transitions,
  translation checker) recomputed by vm_compute, lazy
  kernel reduction and native_compute: **agree 321/321**
  pairwise; doctored-value negative control detected. The
  R3 differential's vm_compute outcomes are therefore kernel
  outcomes on this sample.

## What is trusted / partial (not proved)

- Frontend code (32 files / ~18.3k LOC) is not proved to
  emit the model IR: R4 proves the checker and the model
  lowering; real-IR connection is shape correspondence.
  This refinement gap is the largest single item beyond R6.
- LLVM 19.1.1 (17.0.6 also verified), linker, C seed,
  bridge/host seam, allocator, scheduler implementation,
  glibc/libm, OpenSSL/SQLite/zlib/Argon2 and other native
  libraries, Coq kernel + vm_compute, Python harnesses:
  enumerated with sizes/evidence/failure modes in
  TRUSTED_BASE.md.
- Subset boundaries: i32/bool/Result core; branch/loop
  joins require equal output contexts; closures copy
  captures only (borrow/move captures, FnMut/FnOnce state
  deferred); strings byte-lists (ordering/interpolation
  deferred); int vectors (move-only elements deferred);
  generics/classes/floats not modelled; concurrency is an
  abstract state model (fairness partial, real fiber/thread
  semantics test-only); unsafe impl Send/Sync excluded from
  the model by construction, trusted.
- Per-API unsafe audit of the 696 unsafe blocks / 35 impls /
  552 externs not done (N24 partial).

## Remaining beyond R6, priority order

1. Frontend-to-model-IR refinement, or a proved checker run
   per program on actual frontend output in the shipped
   pipeline (moves N14; closes the R4 connection gap).
2. Per-API unsafe/FFI audit, 696 sites (N24), starting with
   the 35 unsafe impls and 339 nx2_* bridge symbols.
3. Subset depth: generics/classes, floats (S4.x), borrow/
   move captures + FnMut/FnOnce, move-only elements,
   string ordering/interpolation, dicts.
4. Concurrency depth: fairness proof, real fiber/thread
   semantics correspondence, atomics/orderings (S7.2).
5. Extraction of the checker/model to executable code with
   the extraction step itself in the trusted base, or a
   proved real-IR checker; campaign scale (1M fuzz / 100k
   differential / 50k interpreter gates still not met).
6. Owner-gated, unchanged: N60 security channel, signing,
   support/CI, native Windows/macOS, independent consumers.

## F1 addendum (28 Dec 2026, frontend-to-model-IR refinement)

F1 DONE/CHECKED for the straight-line int fragment:
theories/RealIR.v 3493 lines, 11 theorems + 80 lemmas +
8 examples; Core.v checked_rem INT_MIN%-1 model bug fixed
(S3.3 trap, rem_intmin_neg1). Totals 98 theorems +
109 lemmas + 67 examples = 274 declarations (inventory
regenerated by assurance gate). check_real_sound: accepted
real-IR fragment sequence has identical observable outcome
to core model exec [SBlock p]. Per-program on actual
frontend output: 500/500 accepted, outcomes equal 500/500,
mutants rejected 1000/1000 (7 classes), round-trip
500/500; translator-only 2000 programs 0 errors,
round-trip 2000/2000. Python translator trusted,
minimized, round-trip controlled. Boundaries: no
if/while/functions/strings/generics/floats; identity-
literal strength reduction and literal-only i64 promotion
rejected by recognizer (sound, incomplete). N14 stays
partial (opt-in prototype tools/check_ir.py, not shipped
pipeline default). Criteria unchanged 39/27/2/1/2.
Remaining: F2 CFG if/while + functions, proved IR-text
parser replacing translator, checker in pipeline,
per-API unsafe audit, subset depth, owner decisions.

## Item 25 addendum (28 Dec 2026, formal expansion A-F)

New theories F2/Checker/Cache/Codegen/Targets/StdTools,
evidence/formal-item25{A,B,C,D,E,F}-20261228.md, suites
tests/item25{a..f}_*.py. A: CFG/functions/identity
literals/strings-vectors-closures subset + proved canonical
IR parser (not LLVM text), 300 genuine/600 mutants.
B: exhaustiveness/usefulness/coherence/narrowing proved,
differential 1116/1116. C: cache hit/seal/canonicalisation/
dropping proved under crypto trusted; real defcache global
renaming currently 0/2 (safe miss, reuse loss, fix owed).
D: bounds/SIMD/asm/HashMap/borrowed-field proved, 69/69.
E: WASM/SPIR-V/embedded/ENOSYS correspondence, unsafe
recount 868/42/618=1528 (+240 unclassified vs item5, N24
partial). F: std contracts/effects/transpiler/safety/WCET
proved in model, differential 117 cases. All Print
Assumptions closed, no Admitted/Axiom. Model-to-implementation
correspondence remains partial/trusted per evidence; this is
not a verified compiler. Traceability labels unchanged
7/22/25/10/3 until clause-level relabelling is audited.
