# Formal verification (0.102 ownership, 0.108 compiler tranche)

Contract: SEMANTICS S6.20. Full scope statement, theorem list,
model-to-implementation mapping and z3 install:
`formal/README.md`.

`formal/ownership.smt2` formalizes one move-only binding's
state machine (Owned/Moved/Dropped/Cleaned, shared/mutable
borrows, closure borrow/borrow_mut/move captures, cleanup
obligation, defer/destructor scope-exit phases, fiber spawn,
Send/Sync boundary guards) and machine-checks, by invariant
induction in z3: no use-after-move/drop, no aliasing mutable
borrow, cleanup exactly once on terminal paths (obligation
transfers on move/capture/spawn, never runs twice, never
lost), borrow escape impossible, defers exactly once and
strictly before destructors, spawn requires Send, sharing
requires Sync, copy of a move-only value has no transition.

`formal/send_sync.smt2` formalizes Send/Sync derivation
(field/capture-wise, constructors, capture modes) and checks:
record derivation sound and complete, `Vector<T>` iff `T`,
`Mutex<T>` Sync iff `T` Send, `Arc<T>` needs both markers,
`Rc`/legacy `string`/`RawPtr` neither, `Cell` not Sync,
borrow capture never Send, borrow_mut capture neither,
FnMut/FnOnce never Sync, nesting cannot launder non-Send.

`tests/formal_ownership.py` (in `make test`) runs the proof
check (`tools/formal_check.py`; skips labelled when no z3 is
obtainable — `pip install --user z3-solver`), a negative
control (aliasing mutant must be caught), an exhaustive BFS
mirror of the transition system, and generated-program
conformance against the real compiler with exactly-once
destruction observed at runtime.

**Honest label: verified model, not a verified compiler.**
Branch joins, generics, resource collections, unsafe/FFI,
codegen and the C seed are outside the model; conformance
samples the operation space. See formal/README.md before
quoting any of this.

## 0.108 — formal semantics, join checker, translation validation

Not a CompCert-style verified compiler. Three additions,
each labelled with what it does and does not establish
(`formal/README.md` is the full scope statement):

- `formal/core_semantics.smt2`: checked-i32 core semantics
  (checked + - * / %, comparisons/branch, environment update,
  sequencing with trap, while variant) with 16 z3 theorems:
  trap iff out of range / zero divisor / INT_MIN/-1, progress
  (no stuck outcome), determinism, trichotomy, type
  preservation, loop variant decreases and exit is exact.
- `formal/branch_join.smt2`: the branch/loop join checker
  against the 0.102 ownership model (joins were explicitly
  unmodelled at 0.102) with 12 z3 theorems: strict join
  equality is sound and complete w.r.t. the model, mixed
  owned/moved/dropped joins and loop move/drop are rejected,
  cleanup obligation and defer/destructor phase are preserved
  across joins. Conformance templates check the real compiler
  implements exactly this (move/drop in one arm only is
  rejected even with no later use).
- `tools/translation_validate.py`: per-program translation
  validation for the core subset — an independent reference
  semantics predicts stdout/trap, the emitted LLVM IR is
  checked site-by-site (checked-overflow intrinsics, guarded
  sdiv/srem, icmp, printf, panic branches), and the built
  program's output/exit must match exactly. Out-of-subset
  programs are rejected as such, never passed. It validates
  the programs it runs on; it does not prove the compiler.

`tests/formal_compiler.py` (in `make test`) runs the proof
check (69 theorems total across the five SMT files), negative
controls for the new models and the validator, 124 generated
translation-validation programs, 18 branch-join conformance
cases and 124 two-binding ownership sequences (expanding the
0.102 644-program one-binding conformance). No language or
stdlib change.

## RC1 arithmetic checks

Run `python3 tools/formal_check.py`. With only system libz3 available,
set `export NIX_Z3="$PWD/tools/z3_local.py"` first. The executable adapter
passes each SMT-LIB input to the system solver and prints its actual output.
The first SAT in arith_elision.smt2 is a witness for the previous unsigned
underflow bug. The following four UNSAT obligations cover identities,
signed 64-bit evaluation of small literals, the repaired 64-bit guard and
narrow-width range checks. The narrow check restates the specification.
The model assumes well-typed values and correct literal recognition. It
does not parse or verify the compiler sources. Run
`python3 tests/checked_arithmetic.py` for deterministic semantic fuzzing
of both real compilers with Python integer oracles, seed 122000.

## Item 28-F — Rocq expansion (29 Dec 2026, local only)

`formal/rocq/theories/Expansion28.v` (180 declarations;
inventory total then 953/953 closed, traceability then
68 clauses with 3 open; superseded by item 29 below) extends the modelled
fragment with generics substitution, classes/dispatch, float
IEEE shape (rounding test-only), closures/FnOnce, strings/
vectors, shifts/bitwise/casts/enums/layout/literals, an
expression-precedence grammar (round-trip examples only),
extern dedup (S7.1c), channel payload type tags and checkpoint
owner containment (the last class-c unsafe sites: channel
fixed, checkpoint contained with same-stack setjmp contract
labelled), TSan fiber-switch discipline, checker/codegen/
cache/targets/stdlib contracts, and composition of the proved
canonical IR parser with the proved real-IR recognizer (no
trusted translator in that fragment). Differential:
`tests/item28f_formal.py` 105/105. Evidence:
`evidence/item28-f-formal.md`. Still **not a verified
compiler** — LLVM and the C seed remain trusted, and
frontend-to-model correspondence is differential-tested.

## Item 29 — closure (29 Dec 2026, local only)

`formal/rocq/theories/Closure29.v` (30 declarations;
inventory total **983/983 closed**, traceability **69
clauses: 7 proved-subset / 39 partial / 14 test-only /
9 trusted / 0 open**) models the checkpoint contract
(S7.5 checker gate + owner containment), module-private
visibility (S6.25), and the S0.7 emitted shape. S6.17 and
S8.1 closed as scoped test-only claims (local OpenSSL
differential + fake ACME; verified target matrix);
public-CA/live ACME and native Windows/macOS execution
remain owed external evidence, skip-labelled in the
suites. Evidence: `evidence/item29-closure-formal.md`.
Still **not a verified compiler**.
