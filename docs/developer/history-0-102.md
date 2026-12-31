# 0.102 — formal ownership model

How it was built: model first, from SEMANTICS S6.5/S6.7/
S6.10/S6.11/S6.12 as written, not from compiler internals.
`formal/ownership.smt2` is one binding's transition system
(20 ops: use/move/drop, borrow/borrow_mut begin/end,
scope-exit defer and destructor phases, closure
move/borrow/borrow_mut capture and drop, escape attempts,
fiber spawn, defer register, thread share, task end, and a
copy op with no transition); safety is invariant induction
in z3 (base + step + 11 property theorems, each checked as
unsat negation, with sat consistency checks so nothing is
vacuous). `formal/send_sync.smt2` is the derivation equations
with 20 boundary theorems. The first invariant draft was
genuinely too weak (scope-exit phase allowed a live borrow);
z3's counterexample found it and the invariant was
strengthened — that is the point of the exercise.
`tools/formal_check.py` locates a user-local z3
(`pip install --user z3-solver`, verified 5.5.0) and exits 3
labelled when none exists. `tests/formal_ownership.py` adds
a negative control (aliasing mutant must be caught), an
exhaustive BFS mirror, and generated-program conformance:
all operation sequences to length 3 plus seeded length-6
sequences compiled against model predictions, exactly-once
destruction observed in accepted programs.

Why: formal verification was the last queued item after Go
parity, C things; ownership is the core worth proving first
because every other guarantee (cleanup, race freedom at
boundaries) rests on it. Scope is labelled everywhere:
verified model + sampled compiler agreement, not a compiler
proof; branch joins/generics/collections/unsafe/codegen are
outside. No language or stdlib change (version strings,
docs, formal/, tests, Makefile gate line only).

Gates 11,970 PASS, 4 skipped; parity vs 0.101 77 examples, 55 IR-identical modulo version, 22 same-error, 0 diffs; selfhost
byte-identical; upgrade+recovery from 0.101 verified.
Not stable/1.0.
