# R1/R2 core subset definition

The first mechanized subset is deliberately the part of Nox
that the existing SMT models and translation validator already
cover, so Rocq proofs connect to running evidence instead of
floating beside it. Each construct names its SEMANTICS clause.

## Included in R1

| Construct | Clauses | Existing evidence to connect |
|---|---|---|
| i32 literals, variables, `let`, assignment | S1.2, S1.3, S6.2 | translation_validate.py subset |
| checked `+ - *`, unary `-` (trap on overflow) | S3.1, S3.2, S0.2 | core_semantics.smt2 C1–C16 |
| truncating `/ %`, trap div-by-zero, INT_MIN/-1 | S3.3 | checked_arithmetic.py (256 runs) |
| comparisons, `if/else`, `while`, blocks | S3.4, S6.6 | formal_compiler.py 124 programs |
| `print` of int (observable output) | S4.2 analogue | translation validation layer 3 |
| panic as terminal outcome (exit 101) | S0.1, S0.4 | panic suite 64/64 |
| move-only binding states, borrow/borrow_mut | S6.5, S6.7 | ownership.smt2 T0–T12 |
| cleanup exactly once, defer LIFO | S6.5 | cleanup_order.smt2 D1–D10 |
| must-use Result obligation state | S6.24 | must_use_result.smt2 M1–M10 |
| bounds-checked index, elision precondition | S6.3 | bounds_elision.smt2 B1–B10 |

## Explicitly excluded from R1 (later R-stages)

Floats (S4), pointers/unsafe/FFI (S5, S7), closures (S6.10),
fibers/concurrency (S6.11, S7.3), generics/classes, strings,
collections, Send/Sync derivation (S6.12, R2), backend IR and
LLVM (R4/R5), C seed (R5). Exclusion is a scope label, never
a claim that these are verified.

## Semantics style

Small-step operational semantics over an explicit store with
binding states (owned / moved / dropped / borrowed /
borrow_mut), outcomes `Done | Panic(reason) | Running`, and
observable print trace. Typing is a separate judgment so R2
can state progress/preservation; the ownership state machine
is part of the store typing, mirroring ownership.smt2.

## R2 expansion (checked, theories/Soundness.v)

Statement typing with ownership state + must-use
obligation list; exec progress/preservation; Send/Sync
derivation (S6.12, unsafe impl excluded/trusted);
expression core with named recursive functions (fuel),
closures (copy captures), strings (byte-list
concat/len/eq), int vectors (index/push/len). Deferred:
borrow/move captures, FnMut/FnOnce state, string
ordering/interpolation, move-only elements, generics/
classes, floats, concurrency semantics. Branch/loop
joins require equal output contexts in the model.
