# 0.119 — Concurrency performance tranche

The 0.115 scheduler serialized queues, channels, spawn and
completion on one mutex (`as_lock`). 0.119 shards the hot
paths without changing the language, the async API or the
Send/Sync proof:

- Per-worker ring deques and the global deque each have a
  spinlock; workers pick/run/yield/complete from their own
  deque without `as_lock` (bounded fast path so timers,
  global work and stealing stay fair). Stealing takes queue
  locks in worker-index order.
- Task/channel registries are atomic-published tables, so
  spawn and channel lookup need no scheduler lock. Task
  records bump-allocate from per-worker arenas (never
  reused: stale handles keep their done state/result).
- Finished stacks recycle through per-worker caches with
  batched refill/flush in front of the global pool and the
  256-stack mmap arena; guard pages are mprotected on
  first carve (previously only the first arena carve was).
- Buffered channel send/receive takes only the per-channel
  spinlock when no waiter needs waking; rendezvous, park,
  close/destroy and select keep `as_lock` -> channel ->
  queue lock order. Wait queues compact and mirror live
  entries atomically for the fast-path waiter test.
- Channel payload slots carry a header and recycle through
  a per-thread cache; `async_payload_take` detaches the
  fabricated Option descriptor in the seam and recycles the
  slot exactly once. Audit-heap mode bypasses the cache.
- Wake handshakes are CAS-claimed (park switch state
  0/1/2), serialized against scheduler bookkeeping by the
  per-task join spinlock (lock order as_lock -> join ->
  queue, enqueue after unlock), and an in-flight token
  count (picked tasks, external wake/spawn) keeps deadlock
  detection from firing while a task is between queues.
  The new MPMC/spawn-churn regression test caught two
  false-deadlock races here (in-flight accounting, then a
  pending wake orphaned by stale-generation bookkeeping);
  both are fixed and the MPMC loop passes 50/50 standalone.

Seam split: `posix_async_spawn.inc` (stack pooling, task
arenas, spawn) joins core/sched/fs_async, each under the
1,200-line cap. Regression coverage: MPMC buffered channel
+ spawn/yield churn + close-drain/destroy-stale in
`tests/concurrency.py`. Benchmark and gate evidence are in
the release report; Go still wins spawn and ping-pong
microbenchmarks on the shared box — no blanket
faster-than-Go claim.
