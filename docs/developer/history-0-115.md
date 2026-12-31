# 0.115 — Concurrency tranche: M:N scheduler, stealing, preemption

The async seam (`std/nx_host/posix_fs_async.inc`, 1,178 lines)
was a single-thread cooperative scheduler: global ready
queue, global select staging/cursor, thread-identity mutex
owners, no parallelism, no preemption. 0.115 splits it into
`posix_async_core.inc` (types, preemption, park, spawn),
`posix_async_sched.inc` (worker loop, stealing, run/yield/
sleep/cancel/join/fd) and `posix_fs_async.inc` (channels,
select, pipe, pprof, stubs), all scheduler/channel state
under one mutex never held across a context switch or user
code.

Design points that matter:

- Default 1 worker = exact 0.78 FIFO behaviour; parallelism
  is opt-in (`async_set_workers`/`NX_ASYNC_WORKERS`, 1..64).
  Per-worker deques, global queue (batched into local),
  steal-half from the busiest peer, measured counters.
- Preemption: timer thread + SIGURG, handler switches only
  when the interrupted PC is in compiler-generated `mini_*`
  code (ranges parsed from the program's own ELF symtab at
  first use). Seam/libc/FFI critical sections are therefore
  never preempted mid-operation; stripped binaries report
  unavailable. Signal mask is blocked in scheduler code and
  while resuming into the handler; errno is preserved.
  Handler also fires for expired timers, stop conditions and
  run deadlines, so join timeouts bind against hogs.
- Two races found by the ping-pong stress and fixed: a
  woken task could be re-picked by another worker before
  the parking task finished switching out (stale context
  resumed while still running) — wake/yield enqueue is now
  deferred until the receiving scheduler confirms the
  switch (`in_switch`/`pending_wake`); and stale scheduler
  bookkeeping after migration could pool a stack twice —
  guarded by a per-task run generation.
- Mutex/RwLock owner identity is now the task inside a
  fiber (stable across migration/preemption), the OS thread
  outside. Select staging is per task, the select cursor and
  pipe write fd are per-task/atomic, panic name is a
  per-worker snapshot, fiber pprof dumps take the scheduler
  lock.

Tests: `tests/concurrency.py` (parallel exactness and
distribution, stealing counters, hog-vs-ticker preemption
plus preemption-off starvation contrast, cancellation,
nested spawn, channel ping-pong, join/cancel/timeout/scope,
deadlock, mutex exactness, select, fd await, 100k tasks,
panic-in-task, Rc-capture reject, spawn from OS thread,
TSan corpus). Bench vs Go 1.22.2 in
`tests/bench_concurrency.py`; numbers and gate counts are
in the release report. Not stable/1.0; Windows/macOS async
remains -ENOSYS.
