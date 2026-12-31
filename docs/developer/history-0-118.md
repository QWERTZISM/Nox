# 0.118 — Unification of the split lines

0.115 (concurrency) and 0.116→0.117 (single-process web
mode, then Valen-inspired group borrowing) were built in
parallel on the 0.114 base. 0.118 is their three-way merge
with 0.114 as base: the only code files changed on both
sides differed in version strings; the substantive 0.115
files (std/async.nx, std/sync.nx, the posix_async seam
split, tests/concurrency.py) and 0.117 files (frontend
ownership/diag, formal/group_borrow.smt2,
tests/valen_group.py, tests/web_single.py) union cleanly.
Docs sections from both lines are kept; the handbook
concurrency chapter moved from 50 to 52 because 0.116/0.117
took 50/51. Stray build artefacts that had leaked into the
parent zips (bootstrap/stage2.o.tmp.*, Makefile.orig) were
dropped. Gates: 12,714 PASS, 4 skipped (gdb session, real-gRPC interop, live MySQL x2; LLVM 19.1.1), 0 warnings; selfhost byte-identical; parity vs both 0.115 and 0.117: 55 IR-identical + 23 same-error, 0 diffs; upgrade+recovery from both 0.115 and 0.117 verified.
