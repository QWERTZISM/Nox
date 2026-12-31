# 0.101 — remaining C things

How it was built: audit first (CINTEROP.md lists what
already existed — unions, volatile, atomics, ptr_offset,
whitelist asm — so nothing was re-claimed). Language forms
went in a new frontend layer `bootstrap/frontend_cinterop.nx`
(between expr and stmt; earlier layers were at the
1,200-line cap), dispatched from primary/statement/declare
with reserved-name entries. Scope ancestry for goto checks
lives in frontend_core (pushed by cfg_begin/scoped_block/
range_loop). The seam group is `std/nx_host/cinterop.inc`
(varargs dispatch generated per kind pattern, checkpoint
jmp_buf stack, signal self-pipe) behind `std/cinterop.nx`.
`tools/cheader.py` is dispatched from `nx` like cover.

Why: replacing C needs asm/pointers/varargs/setjmp/signals/
goto; the design rule was that every C UB becomes a reject,
trap or error code. Adversarial cases are in
tests/cinterop.py alongside the positive paths.

Gates 11,291 PASS, 4 skipped, LLVM 19.1.1; parity vs
0.100 77 examples, 55 IR-identical modulo version, 21 same-error, 1 new-only (cinterop), 0 diffs; selfhost byte-identical; upgrade+recovery
from 0.100 verified. Limits in CINTEROP.md. Not stable/1.0.
