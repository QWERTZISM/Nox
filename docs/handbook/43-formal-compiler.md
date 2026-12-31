# Formal compiler tranche: semantics, joins, translation validation

## The problem

0.102 formalized the ownership core and machine-checked it
with z3, but said plainly what it did not cover: branch
joins, codegen, and the compiler itself. A model that stops
at straight-line code leaves the two questions users actually
ask — "is the checker right at a merge point?" and "did the
compiler preserve my program?" — answered only by tests.

## Why this feature exists

0.108 attacks both without claiming a CompCert-style
verified compiler. `formal/core_semantics.smt2` formalizes
the checked-i32 core (16 theorems: arithmetic traps iff out
of range, division traps exactly on zero divisor or
INT_MIN/-1, progress, determinism, branch and environment
rules, while-loop variant). `formal/branch_join.smt2`
formalizes the join checker against the ownership model
(12 theorems: strict join equality — both arms must end in
the identical ownership state — is sound and complete
w.r.t. the model; move/drop in one arm only and loop
move/drop are rejected; cleanup obligation and
defer/destructor phase survive joins). And
`tools/translation_validate.py` validates individual
core-subset programs three ways: an independent reference
semantics predicts stdout/trap, the emitted LLVM IR is
checked site-by-site for checked-overflow intrinsics,
guarded division, comparisons, prints and panic branches,
and the built program must match exactly. Out-of-subset
programs are labelled, never passed.

```Nox
let x:int=40;
let y:int=x+2;
print(y);
```

```output
42
```

## What breaks without it

Without the join model, "move in one arm" is folklore: the
compiler rejects it even with no later use, and nobody could
say whether that was the rule or an accident. Without
translation validation, a lowering bug that dropped an
overflow check would pass every test that never overflowed.
The negative controls in `tests/formal_compiler.py` prove
the checkers can fail: weakening the join rule, removing
the add trap, or replacing a checked intrinsic with a plain
add in the IR are all caught.

## Exercise

Write a core-subset program with a loop and a trapping
division, run `python3 tools/translation_validate.py` on
it, then add a string and watch it report OUT-OF-SUBSET
instead of passing.

## Common mistake

Quoting this as "the compiler is verified". It is not:
61 machine-checked theorems about models, conformance
against the real compiler, and per-program validation for
a core subset. Generics, collections, unsafe/FFI, codegen
below LLVM IR and the C seed remain outside the formal
scope (FORMAL.md states it in full).
