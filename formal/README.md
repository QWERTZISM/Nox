# Formal verification (0.102 ownership, 0.108 compiler tranche)

## Model inventory (regenerated Phase 2, N16)

Authoritative manifest: `tools/formal_check.py` EXPECTED.
10 models, 113 theorems (unsat) + 19 consistency checks (sat),
z3-verdict-exact; a missing/extra check fails the gate.

| Model | Theorems | Scope |
|---|---:|---|
| `arith_elision.smt2` | 4 | arithmetic-check elision guards |
| `ownership.smt2` | 13 | one move-only binding state machine |
| `send_sync.smt2` | 20 | Send/Sync derivation (S6.12) |
| `core_semantics.smt2` | 16 | checked-i32 core (S3) |
| `branch_join.smt2` | 12 | strict ownership join equality |
| `group_borrow.smt2` | 8 | group borrowing / churn (S6.22) |
| `must_use_result.smt2` | 10 | must-use Result obligation (S6.24) |
| `bounds_elision.smt2` | 10 | bounds-check elision arithmetic (S6.3) |
| `cleanup_order.smt2` | 10 | unified cleanup order (S6.5) |
| `multi_binding.smt2` | 10 | multi-binding frame property |

Clause traceability: `formal/CLAUSE_MAP.md` (N02).
Rocq track (R1–R6, preparation only, no proof checked yet):
`formal/rocq/README.md`. Negative controls: weakening a model
guard must flip a theorem verdict (tests/formal_compiler.py,
tests/phase2_conformance.py).

Machine-checked model of the ownership rules in SEMANTICS.md
S6.5 (cleanup), S6.7 (move-only), S6.10 (closures), S6.11
(fibers) and S6.12 (Send/Sync), plus conformance tests that
connect the model to the implementation.

## Honest scope — read this first

This is a **formal model with machine-checked theorems**, not a
proof of the compiler. What is established:

1. The binding state machine in `ownership.smt2` (states
   Owned/Moved/Dropped/Cleaned, shared/mutable borrow counts,
   closure borrow/borrow_mut captures, cleanup obligation,
   defer registration/running, scope-exit phases, fiber spawn,
   Send/Sync boundary guards) satisfies the safety theorems
   below for **all** transition sequences, by invariant
   induction checked with z3.
2. The Send/Sync derivation equations in `send_sync.smt2`
   (field/capture-wise derivation, constructor rules, capture
   modes) imply the boundary theorems below.
3. `tests/formal_ownership.py` checks model/compiler agreement:
   every generated operation sequence up to length 3 (plus
   seeded length-6 sequences) over one move-only binding is
   compiled with the real frontend and the verdict compared to
   the model's prediction; accepted programs run and must
   destroy the resource exactly once. Fixed templates cover
   live closure captures, borrow escape, fiber spawn, Send/Sync
   boundaries, and defer/destructor order. An exhaustive BFS
   mirror of the SMT transition system asserts the invariant
   and safety properties on every reachable state/transition.

What is **not** established: that the compiler implements the
model for all programs (the conformance suite samples the
operation space; it does not cover branches/loops joins,
generics, collections of resources, raw pointers/unsafe, FFI,
or multi-binding aliasing), that codegen preserves the checked
semantics, or anything about the C seed, the runtime seam, or
concurrent execution. `unsafe` and `unsafe impl Send/Sync`
remain trusted, exactly as S6.12 states. Do not quote this as
"the compiler is verified".

## Running the proof check

z3 is obtained user-locally, no sudo:

```sh
pip install --user z3-solver        # ~/.local/bin/z3
# or, into a workspace-local prefix:
pip install --target ~/workspace/z3-local z3-solver
python3 tools/formal_check.py       # or: make test (gate suite)
```

`tools/formal_check.py` looks up `$NIX_Z3`, then `z3` on PATH,
then `~/.local/bin/z3`, then `~/workspace/z3-local/bin/z3`.
Exit 3 means no z3 was found and the proof was **not** checked;
the gate suite records that as a skip, never a pass. Verified
with z3 5.5.0 (z3-solver wheel). The files are plain SMT-LIB;
any SMT solver with integer/boolean support should reproduce
the verdicts.

Each file starts with consistency checks that must answer
`sat` (the axioms are satisfiable, so the theorem results are
not vacuous), then theorem checks asserting the **negation** of
each theorem, which must answer `unsat`. The gate also runs a
negative control: weakening the `borrow_mut` guard to allow a
live shared borrow must turn a theorem `sat`, proving the
checker would catch an aliasing model.

## Theorems — ownership.smt2

- T0/T1: the initial state satisfies the invariant and every
  transition preserves it (induction over all sequences).
- T2: no use-after-move/drop/clean; no owner use under a
  mutable borrow.
- T3: no aliasing mutable borrow — at most one, and never
  together with a shared borrow, before or after any step.
- T4: cleanup (destructor) runs at most once; once run, never
  again.
- T5: cleanup exactly once on terminal paths — `drop` and
  scope exit of an owned binding run it; move, closure
  move-capture and fiber spawn-move transfer the obligation
  without running or losing it; closure drop / task end run it
  for the moved resource.
- T6: borrow escape is impossible — no named-conversion /
  return / store / fiber-spawn transition exists while a
  borrow capture is live; the escaped flag never becomes true.
- T7: a borrowed binding cannot move, drop, be move-captured,
  or be spawned.
- T8: defers run exactly once, all of them, strictly before
  destructors; no defer registers during scope exit.
- T9: fiber spawn-move requires Send; sharing requires Sync.
- T10: closure move-capture consumes the binding; copying a
  move-only value has no transition at all.
- T11: closure `borrow_mut` capture is exclusive — while live,
  the owner cannot be used, moved, dropped, or re-borrowed.
- T12: a dropped/cleaned binding admits no further
  use/move/drop/borrow/capture/spawn transition.

## Theorems — send_sync.smt2

- S1/S2: a record is Send (Sync) iff every field is —
  derivation is sound and complete for records.
- S3: `Vector<T>` crosses iff `T` crosses.
- S4: `Mutex<T>` is Sync exactly when `T` is Send (interior
  mutability does not launder a non-Send payload).
- S5: `Arc<T>` needs both markers of `T`.
- S6: `Rc`, legacy `string`, `RawPtr` are neither Send nor
  Sync; `Cell` is not Sync.
- S7/S8: a borrow capture is never Send and is Sync exactly
  when the borrowed type is; a borrow_mut capture is neither.
- S9: FnMut/FnOnce environments are never Sync.
- S10/S11: one non-Send capture poisons the closure
  environment; a spawnable (Send) environment contains no
  borrow/borrow_mut capture.
- S12: nesting cannot launder a non-Send type
  (`Vector<Mutex<Rc>>` shape is neither Send nor Sync).

## Model-to-implementation mapping

| Model op | Source form | SEMANTICS |
|---|---|---|
| Use | `t.read()`, passing/reading `t` | S6.7 |
| Move | `let u = move t;`, `return move t;` | S6.5/S6.7 |
| Drop | `drop(t);` | S6.5 |
| BorrowBegin/End | `borrow t as v { ... }` | S6.7 |
| BorrowMutBegin/End | `borrow_mut t as v { ... }` | S6.7 |
| ExitDefers/ExitDestructors | scope exit, all paths | S6.5 |
| CaptureMove/Borrow/BorrowMut | `closure [move/borrow/borrow_mut t:T]` | S6.10 |
| ClosureDrop | `drop(f);`, FnOnce call | S6.10 |
| EscapeNamed | named-type conversion, return, store | S6.10 |
| SpawnBorrow/SpawnMove | `runtime.spawn(closure once [...])` | S6.11/S6.12 |
| DeferRegister | `defer call;` | S6.5 |
| ShareThread | `T: Sync` bound, shared state | S6.12 |
| TaskEnd | task completion/cancellation cleanup | S6.11 |
| Copy | `let u = t;` on move-only — rejected | S6.7 |

Known modelling simplifications: one binding (no inter-binding
aliasing), borrow counts abstract lexical nesting, defer
snapshot values are abstracted to counts (order among defers
and destructors is checked at runtime by the conformance
templates, and LIFO/reverse order is S6.5), panic/trap paths
run no cleanup by S0.1 and are outside the model, and branch
joins (inconsistent ownership across arms) are represented
only insofar as each arm is a transition sequence — the join
rule itself is tested by tests/ownership.py, not modelled.

## 0.108 additions

### core_semantics.smt2 — theorems C1-C16

Checked-i32 core: trap-add/sub/mul iff the mathematical
result leaves i32 (C1-C3; mul checked on bounded operands,
the unbounded statement is the definition and is exercised
per program by translation validation), progress/no-stuck
(C4), determinism (C5), division/modulo trap exactly on zero
divisor or INT_MIN/-1 (C6), comparison trichotomy (C7),
branch selection (C8), environment update lookup (C9),
sequencing trap short-circuits (C10), while variant strictly
decreases and preserves i<=n (C11), while exit i=n (C12),
boundary exactness (C13), no wrap sign order (C14),
observation order/count under trap (C15), type preservation
(C16).

### branch_join.smt2 — theorems J1-J12

Strict join equality (both arms end in the identical
ownership state) checked against the 0.102 model: join
soundness/completeness (J1/J2/J12), mixed-state rejection
(J3), use-after-join safety (J4), cleanup obligation exactly
once across a join (J5), borrow-count joins never alias
(J6), loop back-edge rejects move/drop bodies (J7) and
preserves the invariant per iteration (J8), nested joins
symmetric/transitive (J9), no-else join (J10),
defer/destructor phase joins only when equal (J11).

### Translation validation (tools/translation_validate.py)

Per program, for the core subset only (i32 let/assign,
checked arithmetic, comparisons, if/else, while, print):
reference-semantics prediction vs IR lowering shape
(site-counted checked-overflow intrinsics, guarded
sdiv/srem, icmp, printf, panic branches) vs executed
stdout/exit (0 or trap 101). This is the standard
translation-validation bargain: trust moves from the whole
compiler to a small checker plus the reference semantics,
for the programs actually validated. It is not a proof
that unvalidated programs, or features outside the subset
(ownership, closures, generics, collections, FFI, codegen
below LLVM IR, the C seed, the runtime seam), are correct.
Negative controls in tests/formal_compiler.py tamper with
the models and the IR and must be caught.
