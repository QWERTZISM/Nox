# 0.92 — Context/concurrency (Go parity)

Why: Go's backend strength is not net/http alone; it is
context propagation plus errgroup/sync discipline through
every handler, client and goroutine. 0.91 closed the wire;
0.92 closes the propagation.

How: `std/context.nx` is a clone-sharing handle over seam
state (event + lock + refcount, the std/sync substrate
pattern): parent chain for cancel/deadline/values, first
cancel wins with cause, lazy materialization of ancestor
cancellation into the child event so waiters wake.
`context_with_*` returns a `ContextPair` (no tuples).
Ambient context lives in a seam registry keyed by fiber
task inside the scheduler and thread-local outside it —
the one place a plain thread-local would leak between
interleaved fibers. `std/context_async.nx` (spawn_ctx/
inheriting, Done channel, ctx channel/select/sleep),
`std/errgroup.nx` (fiber + thread engines, first-error
cancel, limit/try_go), `std/thread_job.nx` (closure jobs
on OS threads via new `nx2_thread_start_closure` seam,
cleanup exactly once even on create failure),
`std/sync_go.nx` (WaitGroup/Once/Pool/SyncMap). Web
dispatch creates the request context (app
`request_timeout_ms`), middleware enriches values, cancel
on return; HTTP/Redis/PG clients gained ctx forms
(1004/1005, socket timeout = remaining, discard on ctx
error). `--race` adds LLVM `module(tsan)` instrumentation
+ `sanitize_thread` in the backend (both drivers, native
link `-fsanitize=thread -no-pie`); `tools/race_report.py`
wraps it. The TSan corpus immediately found a real seam
race (`ThreadSlot.done` plain write vs join polling) —
fixed with seq-cst atomics, which is the tool working as
intended. Assessment and limits: `RACE.md` (not a Go
`-race` clone; fibers' logical races are out of scope).

Proof: `tests/context_concurrency.py` (context core,
sync types, fiber/thread errgroup first-error cancel,
per-fiber ambient isolation, web request context, HTTP/
Redis ctx against loopback fakes incl. cancelled-never-
dialed, TSan clean corpus + deliberate race reported),
all audit-heap clean where applicable.
