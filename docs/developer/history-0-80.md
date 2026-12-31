# 0.80 — Panic UX

How it was built, why, and what it does not claim.

## Problem

Every checked failure — overflow, division by zero, index out
of bounds, allocation failure — lowered to a branch to one
shared `overflow:` block per function containing
`llvm.trap`. The process died with SIGILL (exit 132), no
message, no location. For a language aiming at production
backends and kernels, that is the worst failure UX: a
supervisor cannot log why a worker died, and a developer
cannot tell an overflow from a bounds bug without a debugger.

## Design fitted to the existing compiler

The guard structure was already ideal: every checked
operation computes a bad-flag and branches. The tranche
retargets that branch:

- `guard_reason(flag, reason)` (frontend
  `bootstrap/frontend_core.nx`, mirrored in the C seed)
  registers a deduplicated panic site
  `{reason,file,line,col,function}` — location from the
  enclosing statement offset (`statement_at` / seed statement
  token), file as the module-relative path — and branches to
  a per-function cold block calling
  `@nix.panic(site, msg)`. The hot path is instruction-for-
  instruction the old check plus branch; only the target
  label changed. Site/string/symbol registries are
  hash-bucketed with chunked appends so self-build stays
  near-linear.
- `@nix.panic` is emitted once per module, only when a site
  exists (panic-free programs keep byte-identical IR apart
  from the version string). Hosted it prints the stable
  format to stderr, reads `NIX_BACKTRACE`, calls the hook,
  symbolizes `backtrace()` frames against an embedded
  `{address,name}` table of defined functions (internal and
  stripped functions still name; an end sentinel keeps
  foreign frames `<unknown>` instead of misattributing them
  to the last user symbol), flushes stdio, and `_Exit(101)`.
  Freestanding it calls the hook if present and traps.
- `panic`/`assert`/`unreachable` are statements, not
  functions: terminal like `return`, assert message lowered
  inside the failure block only (token offset recorded,
  skipped, reparsed with ownership state restored). Names
  are reserved in both compilers; bootstrap sources use none
  of the new syntax, so the 0.79 driver and `nxir` still
  build/recover the 0.80 compiler.
- The hook `nix_panic_handler` is unmangled with a weak
  reference, so a separate unit can provide it at link time.
  The demo kernel defines it (UART print + `wfi` halt) and
  gains a shell `panic` command, qemu-verified.
- Fiber context comes from weak seam symbols
  (`nx2_panic_task_id/name` in `std/py_host.c`), so ordinary
  programs need no async linkage; `spawn_named`/`set_name`
  copy the name into the task struct. The web supervisor
  keeps worker stderr inherited (capturing it would buffer
  logs and risk pipe deadlock) and logs exit 101 with the
  panic reason directly above its restart line.

## What it does not claim

No unwinding, no per-task recovery, no per-frame source
lines, no precise operator columns (statement granularity),
no Windows/macOS native execution evidence (backtrace is
labelled unavailable on Windows; macOS uses the same weak
`backtrace()` path, unexecuted natively). Inlined and
tail-called frames may be absent from backtraces. Double
panic (inside the hook) and the freestanding no-hook default
remain bare traps by design.
