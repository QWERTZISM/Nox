# 0.108 — Formal verification compiler tranche

Core semantics (16 z3 theorems) + branch-join checker vs the
0.102 ownership model (12 theorems; 61 total) + per-program
translation validation for the core subset
(tools/translation_validate.py). Conformance expanded: 124
TV programs, 18 join cases, 124 two-binding sequences.
Honestly not a verified compiler (FORMAL.md). No language/
stdlib change. Gates 12,324 PASS, 4 skipped (gdb session, real-gRPC interop, live MySQL x2; LLVM 19.1.1), 0 warnings; selfhost byte-identical; parity vs 0.107 77 examples, 55 IR-identical modulo version, 22 same-error, 0 diffs; upgrade+recovery from 0.107 verified (see release report).
