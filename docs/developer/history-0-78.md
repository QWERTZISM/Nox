# 0.78 — Async/fibers

State-of-the-art queue item 3: async/fibers. This page was
missing from the developer handbook until 0.87 (the index
jumped 0.77 -> 0.79); written from the 0.78 README section.

- `std/async.nx`: stackful cooperative tasks. Spawn
  `closure once` jobs on mmap stacks with guard pages under a
  FIFO scheduler on one OS thread; x86_64 asm context switch
  measured ~67 ns, ucontext on other Linux architectures,
  Windows/macOS labelled -ENOSYS, never thread-per-task.
- Yield/sleep, typed bounded and rendezvous channels with
  backpressure, multi-way receive select with timeout arm and
  rotating fairness, structured `AsyncScope`
  join/cancel/timeout, cooperative cancellation observed at
  await points with defer/destructor cleanup exactly once,
  epoll fd await, deadlock detection.
- No new spawn syntax: closure capture rules are the escape
  rules (borrow captures into a task are compile errors).
  New unsafe `addr_of(place)` intrinsic (reserved,
  frontend-only). SEMANTICS S6.11.
- Limits: a panic or stack-guard fault in a task kills the
  process; in-process isolation is not claimed. See
  `examples/async.nx`, `tests/async.py`,
  `tests/bench_async.py`. Not stable/1.0.
